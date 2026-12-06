const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
const TOKEN_KEY = "procure_token";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export const getToken = (): string | null =>
  typeof window === "undefined" ? null : localStorage.getItem(TOKEN_KEY);
export const setToken = (t: string) => localStorage.setItem(TOKEN_KEY, t);
export const clearToken = () => localStorage.removeItem(TOKEN_KEY);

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
  company?: string | null;
  company_city?: string | null;
  role?: string | null;
  confidence?: "firm" | "indicative" | "quote"; // missing in jobs made before this upgrade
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

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let res: Response;
  try {
    res = await fetch(`${API}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the API running?");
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
    if (res.status === 401 && token) clearToken();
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
    setToken(r.access_token);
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