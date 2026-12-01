import type { Report, Supplier } from "@/lib/api";

const inr = (n: number) =>
  new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(n);

const safeLink = (url: string) => /^https?:\/\//i.test(url);

function SupplierRow({ s, unit }: { s: Supplier; unit: string }) {
  const d = s.details;
  return (
    <tr className="border-t border-gray-100 align-top">
      <td className="py-3 pr-3">
        <div className="font-medium">{s.domain}</div>
        <div className="text-xs text-gray-500">{s.price_type}</div>
        {safeLink(s.link) && (
          <a
            href={s.link}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs text-blue-600 underline"
          >
            Open listing
          </a>
        )}
      </td>
      <td className="py-3 pr-3">
        {s.price_per_base != null ? (
          <>
            <div className="font-medium">
              ₹{inr(s.price_per_base)}/{s.base_unit ?? unit}
            </div>
            {s.est_total != null && (
              <div className="text-xs text-gray-500">about ₹{inr(s.est_total)} total</div>
            )}
          </>
        ) : (
          <span className="text-sm text-gray-500">Ask for a quote</span>
        )}
      </td>
      <td className="py-3 pr-3 text-xs">
        {d?.availability && <div>Stock: {d.availability}</div>}
        {d?.min_order && <div>Min order: {d.min_order}</div>}
        {d?.delivery_terms && <div>Delivery: {d.delivery_terms}</div>}
        {d?.phone && <div>Phone: {d.phone}</div>}
        {d?.email && <div>Email: {d.email}</div>}
        {!d && <span className="text-gray-400">No page details</span>}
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

export default function ReportView({ report }: { report: Report }) {
  return (
    <div className="space-y-8">
      {report.assumptions.length > 0 && (
        <div className="rounded-md bg-gray-50 p-3 text-sm text-gray-700">
          <strong>Assumptions:</strong> {report.assumptions.join(" · ")}
        </div>
      )}
      {report.questions.length > 0 && (
        <div className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">
          <strong>To improve results, tell us:</strong> {report.questions.join(" · ")}
        </div>
      )}

      {report.items.map((ir, i) => {
        const unit = ir.item.base_unit ?? ir.item.unit ?? "unit";
        return (
          <section key={i} className="rounded-xl border border-gray-200 bg-white p-4">
            <h3 className="text-lg font-semibold capitalize">
              {ir.item.name}
              {ir.item.variety_or_spec ? ` (${ir.item.variety_or_spec})` : ""}
              <span className="ml-2 text-sm font-normal text-gray-500">
                {ir.item.quantity} {ir.item.unit} · {ir.city}
              </span>
            </h3>

            <div className="my-3 flex flex-wrap gap-2 text-sm">
              {ir.typical_price != null && (
                <span className="rounded bg-gray-100 px-2 py-1">
                  Typical: ₹{inr(ir.typical_price)}/{unit}
                </span>
              )}
              {Object.entries(ir.typical_by_type).map(([t, v]) => (
                <span key={t} className="rounded bg-gray-100 px-2 py-1">
                  {t}: ₹{inr(v)}
                </span>
              ))}
              {ir.benchmark_range && (
                <span className="rounded bg-blue-50 px-2 py-1">
                  Mandi benchmark: ₹{inr(ir.benchmark_range[0])}–₹{inr(ir.benchmark_range[1])}
                </span>
              )}
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-left text-sm">
                <thead className="text-xs uppercase text-gray-500">
                  <tr>
                    <th className="pb-2">Supplier</th>
                    <th className="pb-2">Price</th>
                    <th className="pb-2">Details</th>
                    <th className="pb-2">Why</th>
                    <th className="pb-2 text-right">Score</th>
                  </tr>
                </thead>
                <tbody>
                  {ir.suppliers.map((s) => (
                    <SupplierRow key={s.link} s={s} unit={unit} />
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        );
      })}

      <p className="text-xs text-gray-500">{report.disclaimer}</p>
    </div>
  );
}