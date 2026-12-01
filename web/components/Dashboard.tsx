"use client";

import { useCallback, useEffect, useState } from "react";
import { api, clearToken, type JobOut, type JobSummary, type Usage } from "@/lib/api";
import ReportView from "./ReportView";

export default function Dashboard({ onLogout }: { onLogout: () => void }) {
  const [text, setText] = useState("");
  const [city, setCity] = useState("Jaipur");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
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

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const r = await api.createJob(text, city);
      setActive(null);
      setActiveId(r.job_id);
      refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the job");
    } finally {
      setSubmitting(false);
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

      <form onSubmit={submit} className="space-y-3 rounded-xl border border-gray-200 bg-white p-4">
        <label className="block text-sm font-medium">Product list</label>
        <textarea
          required
          maxLength={5000}
          rows={5}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={"10 kg potato\n100 L refined sunflower oil"}
          className="w-full rounded-md border border-gray-300 p-3"
        />
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label className="block text-sm font-medium">Delivery city</label>
            <input
              required
              minLength={2}
              maxLength={60}
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="rounded-md border border-gray-300 px-3 py-2"
            />
          </div>
          <button
            disabled={submitting || !!running}
            className="rounded-md bg-black px-5 py-2 font-medium text-white disabled:opacity-50"
          >
            {submitting ? "Submitting..." : "Find suppliers"}
          </button>
        </div>
        {error && <p className="text-sm text-red-600">{error}</p>}
      </form>

      {running && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900">
          Job is <strong>{active?.status}</strong>. Searching suppliers and checking prices.
          This usually takes under a minute per item. You can leave this page open.
        </div>
      )}

      {active?.status === "failed" && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          The job failed: {active.error ?? "unknown error"}
        </div>
      )}

      {active?.status === "done" && active.result && <ReportView report={active.result} />}

      <section>
        <h2 className="mb-2 text-sm font-semibold uppercase text-gray-500">Past jobs</h2>
        {jobs.length === 0 ? (
          <p className="text-sm text-gray-500">No jobs yet.</p>
        ) : (
          <ul className="divide-y divide-gray-100 rounded-xl border border-gray-200 bg-white">
            {jobs.map((j) => (
              <li key={j.job_id}>
                <button
                  onClick={() => {
                    setError("");
                    setActive(null);
                    setActiveId(j.job_id);
                  }}
                  className="flex w-full items-center justify-between px-4 py-2 text-left text-sm hover:bg-gray-50"
                >
                  <span>
                    {new Date(j.created_at).toLocaleString()} · {j.city}
                  </span>
                  <span className="text-gray-500">{j.status}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}