// The browser always talks to /api on its own domain (proxy in dev, Caddy in production).
const API = process.env.NEXT_PUBLIC_API_URL ?? "/api";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

// The short-lived access token lives only in memory. The long session is an
// httpOnly cookie that JavaScript cannot read.
let accessToken: string | null = null;
let onAuthLost: (() => void) | null = null;
let refreshing: Promise<boolean> | null = null;

export const setAuthLostHandler = (fn: () => void) => {
  onAuthLost = fn;
};

async function refreshAccess(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const res = await fetch(`${API}/auth/refresh`, {
          method: "POST",
          credentials: "include",
        });
        if (!res.ok) return false;
        const body = (await res.json()) as { access_token: string };
        accessToken = body.access_token;
        return true;
      } catch {
        return false;
      }
    })().finally(() => {
      refreshing = null;
    });
  }
  return refreshing;
}

/** Called once when the page opens: is there a valid session cookie? */
export const restoreSession = () => refreshAccess();

/** Log out: forget the token here and revoke the session on the server. */
export function clearToken() {
  accessToken = null;
  void fetch(`${API}/auth/logout`, { method: "POST", credentials: "include" }).catch(
    () => undefined
  );
}

export type Details = {
  availability: string | null;
  min_order: string | null;
  delivery_terms: string | null;
  specs: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
};

export type Supplier = {
  domain: string;
  title: string;
  link: string;
  price_type: string;
  price_status: string;
  confidence?: "firm" | "indicative" | "quote";
  company?: string | null;
  company_city?: string | null;
  role?: string | null;
  price_per_base: number | null;
  base_unit: string | null;
  est_total: number | null;
  rating: number | null;
  rating_count: number | null;
  score: number;
  reasons: string[];
  warnings: string[];
  details: Details | null;
};

export type ItemReport = {
  item: {
    name: string;
    quantity: number | null;
    unit: string | null;
    variety_or_spec: string | null;
    brand?: string | null;
    category?: string;
    base_unit: string | null;
  };
  city: string;
  typical_price: number | null;
  typical_by_type: Record<string, number>;
  benchmark_range: [number, number] | null;
  best_pick_link?: string | null;
  suppliers: Supplier[];
};

export type Report = {
  city: string;
  generated_at: string;
  assumptions: string[];
  questions: string[];
  items: ItemReport[];
  disclaimer: string;
};

export type JobOut = {
  job_id: string;
  status: "queued" | "running" | "done" | "failed";
  error: string | null;
  result: Report | null;
};

export type JobSummary = {
  job_id: string;
  status: string;
  city: string;
  summary: string;
  created_at: string;
};

export type Usage = {
  period_days: number;
  jobs: number;
  groq_calls: number;
  total_tokens: number;
  serper_calls: number;
  pages_fetched: number;
  token_cap: number;
  serper_cap: number;
};

export type ExtractedItem = {
  name: string;
  quantity: number | null;
  unit: string | null;
  variety_or_spec: string | null;
  brand: string | null;
  category: string;
  missing_info: string[];
};

export type Extraction = {
  items: ExtractedItem[];
  assumptions: string[];
  questions: string[];
};

export type ConfirmedItem = {
  name: string;
  quantity: number;
  unit: string;
  variety_or_spec: string | null;
  brand: string | null;
  category: string;
};

export type FeedbackKind =
  | "wrong_price"
  | "wrong_product"
  | "wrong_city"
  | "good"
  | "other";

async function request<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);

  let res: Response;
  try {
    res = await fetch(`${API}${path}`, { ...init, headers, credentials: "include" });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check your internet connection.");
  }

  // access token expired: renew it quietly and repeat the request once
  if (res.status === 401 && retry && path !== "/auth/login") {
    if (await refreshAccess()) return request<T>(path, init, false);
    accessToken = null;
    onAuthLost?.();
    throw new ApiError(401, "Your session has ended. Please log in again.");
  }

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail) && body.detail[0]?.msg)
        message = body.detail[0].msg;
    } catch {
      /* keep the default message */
    }
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  signup: (email: string, password: string) =>
    request<{ id: string; email: string }>("/auth/signup", json({ email, password })),

  login: async (email: string, password: string) => {
    const body = new URLSearchParams({ username: email, password });
    const r = await request<{ access_token: string }>("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body,
    });
    accessToken = r.access_token;
  },

  extract: (text: string) => request<Extraction>("/extract", json({ text })),

  createJob: (items: ConfirmedItem[], city: string) =>
    request<{ job_id: string; status: string }>("/jobs", json({ items, city })),

  getJob: (id: string) => request<JobOut>(`/jobs/${encodeURIComponent(id)}`),
  listJobs: () => request<JobSummary[]>("/jobs"),
  usage: () => request<Usage>("/usage"),

  sendFeedback: (f: {
    job_id: string;
    item_name: string;
    supplier_link: string;
    kind: FeedbackKind;
  }) => request<{ ok: boolean }>("/feedback", json(f)),
};