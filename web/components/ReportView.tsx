"use client";

import { useState } from "react";
import { api, type FeedbackKind, type ItemReport, type Report, type Supplier } from "@/lib/api";

const inr = (n: number) =>
  new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(n);

const safeLink = (url: string) => /^https?:\/\//i.test(url);

const CONF: Record<string, { label: string; cls: string }> = {
  firm: { label: "Listed wholesale price", cls: "bg-green-100 text-green-800" },
  indicative: { label: "Indicative", cls: "bg-amber-100 text-amber-800" },
  quote: { label: "Get quote", cls: "bg-gray-100 text-gray-700" },
};

const FEEDBACK: { kind: FeedbackKind; label: string }[] = [
  { kind: "wrong_price", label: "Wrong price" },
  { kind: "wrong_product", label: "Wrong product" },
  { kind: "wrong_city", label: "Not in my city" },
  { kind: "good", label: "Good result" },
];

function quoteMessage(ir: ItemReport): string {
  const it = ir.item;
  const what = [it.brand, it.name, it.variety_or_spec].filter(Boolean).join(" ");
  const qty = [it.quantity, it.unit].filter((x) => x != null && x !== "").join(" ");
  return (
    `Namaste, mujhe ${qty} ${what} chahiye (delivery: ${ir.city}). ` +
    `Kripya wholesale rate, minimum order aur delivery charge bata dijiye. Dhanyavaad.`
  ).replace(/\s+/g, " ");
}

function QuoteActions({ ir, s }: { ir: ItemReport; s: Supplier }) {
  const [copied, setCopied] = useState(false);
  const msg = quoteMessage(ir);
  const digits = (s.details?.phone ?? "").replace(/\D/g, "").slice(-10);
  const email = s.details?.email;

  async function copy() {
    try {
      await navigator.clipboard.writeText(msg);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      window.prompt("Copy this message:", msg);
    }
  }

  const btn = "rounded border border-gray-300 px-2 py-1 text-xs hover:bg-gray-50";
  return (
    <div className="mt-2 flex flex-wrap gap-2">
      {digits.length === 10 && (
        <a
          href={`https://wa.me/91${digits}?text=${encodeURIComponent(msg)}`}
          target="_blank"
          rel="noopener noreferrer"
          className={`${btn} text-green-700`}
        >
          WhatsApp quote
        </a>
      )}
      {email && (
        <a
          href={`mailto:${encodeURIComponent(email)}?subject=${encodeURIComponent(
            "Rate enquiry"
          )}&body=${encodeURIComponent(msg)}`}
          className={btn}
        >
          Email quote
        </a>
      )}
      <button type="button" onClick={copy} className={btn}>
        {copied ? "Copied" : "Copy message"}
      </button>
    </div>
  );
}

function FeedbackMenu({ jobId, itemName, link }: { jobId: string; itemName: string; link: string }) {
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState(false);
  const [err, setErr] = useState("");

  async function send(kind: FeedbackKind) {
    setErr("");
    try {
      await api.sendFeedback({ job_id: jobId, item_name: itemName, supplier_link: link, kind });
      setSent(true);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not send");
    }
  }

  if (sent) return <div className="mt-2 text-xs text-green-700">Thanks, noted.</div>;
  return (
    <div className="mt-2 text-xs">
      {!open ? (
        <button type="button" onClick={() => setOpen(true)} className="text-gray-500 underline">
          Report a problem
        </button>
      ) : (
        <div className="flex flex-wrap gap-1">
          {FEEDBACK.map((f) => (
            <button
              key={f.kind}
              type="button"
              onClick={() => send(f.kind)}
              className="rounded border border-gray-300 px-1.5 py-0.5 hover:bg-gray-50"
            >
              {f.label}
            </button>
          ))}
        </div>
      )}
      {err && <div className="mt-1 text-red-600">{err}</div>}
    </div>
  );
}

function SupplierRow({
  s,
  unit,
  ir,
  best,
  jobId,
}: {
  s: Supplier;
  unit: string;
  ir: ItemReport;
  best: boolean;
  jobId?: string;
}) {
  const d = s.details;
  const conf = CONF[s.confidence ?? (s.price_per_base != null ? "firm" : "quote")];
  return (
    <tr className={`border-t border-gray-100 align-top ${best ? "bg-green-50" : ""}`}>
      <td className="py-3 pr-3">
        {best && (
          <div className="mb-1 inline-block rounded bg-green-600 px-1.5 py-0.5 text-xs font-medium text-white">
            Best pick
          </div>
        )}
        <div className="font-medium">{s.company ?? s.domain}</div>
        <div className="text-xs text-gray-500">
          {[s.role && s.role !== "unknown" ? s.role : null, s.company_city]
            .filter(Boolean)
            .join(" · ") || s.price_type}
        </div>
        <div className="text-xs text-gray-400">via {s.domain}</div>
        {safeLink(s.link) && (
          <a
            href={s.link}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs text-blue-600 underline"
          >
            Open listing for contact
          </a>
        )}
        {jobId && <FeedbackMenu jobId={jobId} itemName={ir.item.name} link={s.link} />}
      </td>
      <td className="py-3 pr-3">
        <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${conf.cls}`}>
          {conf.label}
        </span>
        {s.price_per_base != null ? (
          <div className="mt-1">
            <div className="font-medium">
              ₹{inr(s.price_per_base)}/{s.base_unit ?? unit}
            </div>
            {s.est_total != null && (
              <div className="text-xs text-gray-500">about ₹{inr(s.est_total)} total</div>
            )}
          </div>
        ) : (
          <div className="mt-1 text-xs text-gray-500">Price not found</div>
        )}
        {(s.confidence ?? "quote") !== "firm" && <QuoteActions ir={ir} s={s} />}
      </td>
      <td className="py-3 pr-3 text-xs">
        {d?.availability && <div>Stock: {d.availability}</div>}
        {d?.min_order && <div>Min order: {d.min_order}</div>}
        {d?.delivery_terms && <div>Delivery: {d.delivery_terms}</div>}
        {d?.phone && <div>Phone: {d.phone}</div>}
        {d?.email && <div>Email: {d.email}</div>}
        {d?.address && <div>Address: {d.address}</div>}
        {!d && <span className="text-gray-400">Contact is on the listing page</span>}
      </td>
      <td className="py-3 pr-3 text-xs">
        {s.reasons.map((r) => (
          <div key={r} className="text-green-700">+ {r}</div>
        ))}
        {s.warnings.map((w) => (
          <div key={w} className="text-amber-700">! {w}</div>
        ))}
      </td>
      <td className="py-3 text-right font-semibold">{Math.round(s.score)}</td>
    </tr>
  );
}

function ItemSection({ ir, jobId }: { ir: ItemReport; jobId?: string }) {
  const unit = ir.item.base_unit ?? ir.item.unit ?? "unit";
  const types = Object.entries(ir.typical_by_type);

  return (
    <section className="rounded-xl border border-gray-200 bg-white p-4">
      <h3 className="text-lg font-semibold capitalize">
        {[ir.item.brand, ir.item.name].filter(Boolean).join(" ")}
        {ir.item.variety_or_spec ? ` (${ir.item.variety_or_spec})` : ""}
        <span className="ml-2 text-sm font-normal normal-case text-gray-500">
          {ir.item.quantity} {ir.item.unit} · {ir.city}
        </span>
      </h3>

      {(types.length > 0 || ir.benchmark_range) && (
        <div className="my-3 flex flex-wrap gap-2 text-sm">
          {types.map(([t, v]) => (
            <span key={t} className="rounded bg-gray-100 px-2 py-1">
              Typical {t}: ₹{inr(v)}/{unit}
            </span>
          ))}
          {ir.benchmark_range && (
            <span className="rounded bg-blue-50 px-2 py-1">
              Mandi reference (not a supplier price): ₹{inr(ir.benchmark_range[0])}–₹
              {inr(ir.benchmark_range[1])}/{unit}
            </span>
          )}
        </div>
      )}

      {ir.suppliers.length === 0 ? (
        <p className="py-3 text-sm text-gray-500">
          No wholesalers or manufacturers found. Try adding the brand or size and search again.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="text-xs uppercase text-gray-500">
              <tr>
                <th className="pb-2">Manufacturer / supplier</th>
                <th className="pb-2">Wholesale price</th>
                <th className="pb-2">Details and contact</th>
                <th className="pb-2">Why</th>
                <th className="pb-2 text-right">Score</th>
              </tr>
            </thead>
            <tbody>
              {ir.suppliers.map((s) => (
                <SupplierRow
                  key={s.link}
                  s={s}
                  unit={unit}
                  ir={ir}
                  best={ir.best_pick_link === s.link}
                  jobId={jobId}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default function ReportView({ report, jobId }: { report: Report; jobId?: string }) {
  return (
    <div className="space-y-8 text-gray-900">
      {report.assumptions.length > 0 && (
        <div className="rounded-md bg-gray-50 p-3 text-sm text-gray-700">
          <strong>Assumptions:</strong> {report.assumptions.join(" · ")}
        </div>
      )}
      {report.items.map((ir, i) => (
        <ItemSection key={i} ir={ir} jobId={jobId} />
      ))}
      <p className="text-xs text-gray-500">{report.disclaimer}</p>
    </div>
  );
}