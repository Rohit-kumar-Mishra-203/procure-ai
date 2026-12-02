"use client";

import { useCallback, useEffect, useState } from "react";
import {
  api,
  clearToken,
  type ConfirmedItem,
  type JobOut,
  type JobSummary,
  type Usage,
} from "@/lib/api";
import ConfirmItems, { draftProblem, toDrafts, type DraftItem } from "./ConfirmItems";
import ReportView from "./ReportView";

export default function Dashboard({ onLogout }: { onLogout: () => void }) {
  const [stage, setStage] = useState<"input" | "confirm">("input");
  const [text, setText] = useState("");
  const [city, setCity] = useState("Jaipur");
  const [drafts, setDrafts] = useState<DraftItem[]>([]);
  const [questions, setQuestions] = useState<string[]>([]);
  const [assumptions, setAssumptions] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [active, setActive] = useState<JobOut | null>(null);
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [j, u] = await Promise.all([api.listJobs(), api.usage()]);
      setJobs(j);
      setUsage(u);
    } catch (e) {
      if (e instanceof Error && /token|credentials|Not authenticated/i.test(e.message)) {
        onLogout();
      }
    }
  }, [onLogout]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // poll the active job until it finishes
  useEffect(() => {
    if (!activeId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;

    async function tick() {
      try {
        const j = await api.getJob(activeId!);
        if (cancelled) return;
        setActive(j);
        if (j.status === "done" || j.status === "failed") {
          refresh();
          return;
        }
      } catch (e) {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : "Could not load the job");
        return;
      }
      timer = setTimeout(tick, 3000);
    }
    tick();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [activeId, refresh]);

  // step 1: read the list and show it for review
  async function review(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const ex = await api.extract(text);
      if (ex.items.length === 0) {
        setError("We could not find any products in that text. Try listing one item per line.");
        return;
      }
      setDrafts(toDrafts(ex.items));
      setQuestions(ex.questions);
      setAssumptions(ex.assumptions);
      setStage("confirm");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read the list");
    } finally {
      setBusy(false);
    }
  }

  // step 2: start the search with the confirmed items
  async function confirm() {
    setError("");
    for (const d of drafts) {
      const problem = draftProblem(d);
      if (problem) {
        setError(problem);
        return;
      }
    }
    if (city.trim().length < 2) {
      setError("Enter the delivery city");
      return;
    }
    const items: ConfirmedItem[] = drafts.map((d) => ({
      name: d.name.trim(),
      quantity: Number(d.quantity),
      unit: d.unit,
      variety_or_spec: d.variety.trim() || null,
      brand: d.brand.trim() || null,
      category: d.category,
    }));
    setBusy(true);
    try {
      const r = await api.createJob(items, city.trim());
      setActive(null);
      setActiveId(r.job_id);
      setStage("input");
      setText("");
      refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the job");
    } finally {
      setBusy(false);
    }
  }

  const running = active && (active.status === "queued" || active.status === "running");

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-4 sm:p-8">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">ProcureAI</h1>
        <div className="flex items-center gap-4 text-sm">
          {usage && (
            <span className="text-gray-500">
              {usage.jobs} jobs · {usage.serper_calls}/{usage.serper_cap} searches (30 days)
            </span>
          )}
          <button
            onClick={() => {
              clearToken();
              onLogout();
            }}
            className="underline"
          >
            Log out
          </button>
        </div>
      </header>

      {stage === "input" ? (
        <form
          onSubmit={review}
          className="space-y-3 rounded-xl border border-gray-200 bg-white p-4 text-gray-900"
        >
          <label className="block text-sm font-medium">
            Product list (one item per line, Hindi or English)
          </label>
          <textarea
            required
            maxLength={5000}
            rows={5}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={"50 kg aloo\n100 L refined sunflower oil\n5 mobile"}
            className="w-full rounded-md border border-gray-300 bg-white p-3 text-gray-900"
          />
          <button
            disabled={busy || !!running}
            className="rounded-md bg-black px-5 py-2 font-medium text-white disabled:opacity-50"
          >
            {busy ? "Reading your list..." : "Review items"}
          </button>
          {error && <p className="text-sm text-red-600">{error}</p>}
        </form>
      ) : (
        <ConfirmItems
          drafts={drafts}
          onChange={setDrafts}
          questions={questions}
          assumptions={assumptions}
          city={city}
          onCity={setCity}
          onBack={() => {
            setStage("input");
            setError("");
          }}
          onConfirm={confirm}
          busy={busy}
          error={error}
        />
      )}

      {running && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900">
          Job is <strong>{active?.status}</strong>. Searching suppliers and checking prices.
          Each item takes about a minute. You can leave this page open.
        </div>
      )}

      {active?.status === "failed" && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          The job failed: {active.error ?? "unknown error"}
        </div>
      )}

      {active?.status === "done" && active.result && (<ReportView report={active.result} jobId={active.job_id} />)}

      <section>
        <h2 className="mb-2 text-sm font-semibold uppercase text-gray-500">Past jobs</h2>
        {jobs.length === 0 ? (
          <p className="text-sm text-gray-500">No jobs yet.</p>
        ) : (
          <ul className="divide-y divide-gray-100 rounded-xl border border-gray-200 bg-white text-gray-900">
            {jobs.map((j) => (
              <li key={j.job_id}>
                <button
                  onClick={() => {
                    setError("");
                    setActive(null);
                    setActiveId(j.job_id);
                  }}
                  className="flex w-full items-center justify-between gap-3 px-4 py-2 text-left text-sm hover:bg-gray-50"
                >
                  <span className="min-w-0">
                    <span className="block truncate">{j.summary}</span>
                    <span className="text-xs text-gray-500">
                      {new Date(j.created_at).toLocaleString()} · {j.city}
                    </span>
                  </span>
                  <span className="shrink-0 text-gray-500">{j.status}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}