"use client";
import { useEffect, useState } from "react";
import { getReaders } from "@/lib/api";
import type { ReaderCompare } from "@/lib/types";
import { useLang, type TKey } from "@/lib/i18n";
import { Card, ErrorState, Skeleton } from "./ui";

const LABEL: Record<string, string> = {
  form: "cmpForm", severity: "cmpSeverity", gstin: "cmpGstin", reference_no: "refNo", issue_date: "issuedOn",
  reply_due_date: "replyDue", "tax_period.label": "taxPeriod", "amounts.tax": "tax", "amounts.interest": "interest",
  "amounts.penalty": "penalty", "amounts.total": "total", reply_form: "cmpReplyForm",
};

const show = (v: string | number | null | undefined) => (v === null || v === undefined || v === "" ? "-" : String(v));

// Recorded outputs only: every reader was run once on these notices and saved by ml/record_readers.py
export function CompareReaders() {
  const { t } = useLang();
  const [d, setD] = useState<ReaderCompare | null>(null);
  const [err, setErr] = useState("");
  const [tick, setTick] = useState(0);
  const [pick, setPick] = useState(0);
  useEffect(() => {
    getReaders().then(setD).catch((e: Error) => setErr(e.message));
  }, [tick]);
  if (err) return <ErrorState message={err} onRetry={() => { setErr(""); setTick((x) => x + 1); }} title={t("errorTitle")} retryLabel={t("retry")} />;
  if (!d) return <Skeleton className="h-40" />;
  const notice = d.notices[pick];
  return (
    <Card className="space-y-4" data-testid="compare">
      <p className="text-sm text-muted">{t("cmpNote")}</p>
      <label className="flex flex-wrap items-center gap-2 text-sm font-medium">
        {t("cmpNotice")}
        <select value={pick} onChange={(e) => setPick(Number(e.target.value))} className="rounded-lg border border-line bg-white px-2 py-1.5">
          {d.notices.map((x, i) => <option key={x.id} value={i}>{x.form} ({x.id})</option>)}
        </select>
      </label>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-sm">
          <thead className="bg-paper text-xs text-muted">
            <tr>
              <th className="px-2 py-2 text-left uppercase">{t("cmpField")}</th>
              <th className="px-2 py-2 text-left uppercase">{t("cmpTruth")}</th>
              {d.readers.map((r) => <th key={r.key} className="px-2 py-2 text-left">{r.label}</th>)}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {d.fields.map((f) => (
              <tr key={f}>
                <td className="px-2 py-1.5 font-medium">{t(LABEL[f] as TKey)}</td>
                <td className="px-2 py-1.5 font-mono text-xs">{show(notice.reference[f])}</td>
                {d.readers.map((r) => {
                  const it = r.items[pick];
                  return (
                    <td key={r.key} data-ok={it.ok[f] ? "yes" : "no"}
                      className={`px-2 py-1.5 font-mono text-xs ${it.ok[f] ? "" : "bg-red-50 font-semibold text-red-700"}`}>
                      {show(it.values[f])}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
          <tfoot className="border-t-2 border-line text-xs">
            <tr>
              <td className="px-2 py-2 font-semibold" colSpan={2}>{t("cmpScore")}</td>
              {d.readers.map((r) => <td key={r.key} className="px-2 py-2 font-semibold">{r.items[pick].right} / {r.items[pick].of}</td>)}
            </tr>
            <tr>
              <td className="px-2 py-2 text-muted" colSpan={2}>{t("cmpAll").replace("{n}", String(d.n_eval))}</td>
              {d.readers.map((r) => <td key={r.key} className="px-2 py-2 text-muted">{(r.field_acc_60 * 100).toFixed(1)}%</td>)}
            </tr>
          </tfoot>
        </table>
      </div>
    </Card>
  );
}
