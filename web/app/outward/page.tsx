"use client";
import { useEffect, useState } from "react";
import { Download, Loader2 } from "lucide-react";
import { ExternalLink } from "lucide-react";
import { outwardFiles, outwardSample, outwardTemplate } from "@/lib/api";
import { useLang, type Dict } from "@/lib/i18n";
import { download, inr, monthLabel } from "@/lib/utils";
import type { OutwardResult, OutwardStatus } from "@/lib/types";
import { checkSize } from "@/lib/image";
import { FileField } from "@/components/FileField";
import { Badge, Button, Card, EmptyState, ErrorState, SectionTitle } from "@/components/ui";

const CHIP: Record<OutwardStatus, string> = {
  short_paid: "bg-rose-100 text-rose-900",
  excess_paid: "bg-sky-100 text-sky-900",
  matched: "bg-emerald-100 text-emerald-900",
};

// API text is English; known steps and citation labels are translated, anything else is shown as is
const STEP_KEYS: [string, keyof Dict][] = [
  ["Check each month", "outStepCheck"],
  ["If the shortfall is real", "outStepPay"],
  ["Paying before any notice is allowed:", "outStepEarly"],
  ["Paying before any notice is allowed under", "outStepEarlyOld"],
  ["If a notice already came", "outStepNotice"],
  ["The system alert DRC-01B", "outStepAlert"],
  ["No month shows less tax", "outStepNone"],
];
const CITE_KEYS: Record<string, keyof Dict> = {
  "Section 50 interest": "outCite50", "Section 73": "outCite73", "Section 74A": "outCite74A", "Section 61 scrutiny": "outCite61",
};

const HEADS = ["igst", "cgst", "sgst", "cess"] as const;

export default function OutwardPage() {
  const { t, lang } = useLang();
  const [g1, setG1] = useState<File | null>(null);
  const [g3, setG3] = useState<File | null>(null);
  const [res, setRes] = useState<OutwardResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function run(fn: () => Promise<OutwardResult>) {
    setBusy(true);
    setErr("");
    try {
      setRes(await fn());
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  // the DRC-01B sample notice links here to run the sample files straight away
  useEffect(() => {
    if (!new URLSearchParams(window.location.search).get("sample")) return;
    const h = setTimeout(() => run(() => outwardSample()), 0);
    return () => clearTimeout(h);
  }, []);

  const label: Record<OutwardStatus, string> = {
    short_paid: t("outShort"), excess_paid: t("outExcess"), matched: t("outMatched"),
  };

  const step = (x: string) => { const k = STEP_KEYS.find(([p]) => x.startsWith(p))?.[1]; return k ? t(k) : x; };
  const cite = (x: string) => (CITE_KEYS[x] ? t(CITE_KEYS[x]) : x);

  const s = res?.summary;
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">{t("outwardTitle")}</h1>
      <p className="max-w-2xl text-muted">{t("outwardIntro")}</p>

      <Card className="flex flex-col gap-3 bg-brand-soft sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm font-medium text-brand-dark">{t("outwardSampleHint")}</p>
        <Button variant="accent" disabled={busy} onClick={() => run(outwardSample)}>
          {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} {t("trySampleFiles")}
        </Button>
      </Card>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (g1 && g3) void run(() => { checkSize([g1, g3]); return outwardFiles(g1, g3); });
        }}
      >
        <Card className="space-y-4">
          <SectionTitle>{t("yourFiles")}</SectionTitle>
          <div>
            <label htmlFor="g1" className="mb-1 block text-sm font-semibold">{t("gstr1Label")}</label>
            <FileField id="g1" testId="gstr1-input" accept=".csv,.xlsx,.json" onFiles={(f) => setG1(f[0] ?? null)} />
          </div>
          <div>
            <label htmlFor="g3" className="mb-1 block text-sm font-semibold">{t("gstr3bLabel")}</label>
            <FileField id="g3" testId="gstr3b-input" accept=".csv,.xlsx,.json" onFiles={(f) => setG3(f[0] ?? null)} />
          </div>
          <p className="text-xs text-muted">{t("sizeHint")}</p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button type="submit" disabled={busy || !g1 || !g3}>
              {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} {t("checkOutward")}
            </Button>
            <Button type="button" variant="outline" data-testid="outward-template" onClick={async () => download("outward-template.csv", await outwardTemplate(), "text/csv")}>
              <Download className="h-4 w-4" aria-hidden /> {t("downloadTemplate")}
            </Button>
          </div>
          <p className="text-xs text-muted">{t("outwardTemplateHint")}</p>
        </Card>
      </form>

      {busy && <p role="status" className="text-sm text-muted">{t("matching")}</p>}
      {err && <ErrorState message={err} onRetry={() => setErr("")} title={t("errorTitle")} retryLabel={t("retry")} />}

      {res && s && res.rows.length === 0 && <EmptyState title={t("outwardEmpty")} text={t("outwardEmptySub")} />}

      {res && s && res.rows.length > 0 && (
        <div className="space-y-5" data-testid="outward-result">
          <div className="grid gap-3 sm:grid-cols-3">
            <Card>
              <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("shortPaidTotal")}</p>
              <p className={`mt-1 text-2xl font-bold ${s.short_paid_total > 0 ? "text-red-700" : ""}`} data-testid="short-total">{inr(s.short_paid_total)}</p>
              <p className="text-sm text-muted">{t("inMonths").replace("{n}", String(s.short_paid_months)).replace("{m}", String(s.months))}</p>
            </Card>
            <Card>
              <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("byHead")}</p>
              <dl className="mt-1 grid grid-cols-2 gap-x-3 text-sm">
                {HEADS.map((h) => (
                  <div key={h} className="flex justify-between gap-2"><dt className="uppercase text-muted">{h}</dt><dd className="font-semibold">{inr(s.short_paid_by_head[h])}</dd></div>
                ))}
              </dl>
            </Card>
            <Card>
              <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("excessPaid")}</p>
              <p className="mt-1 text-2xl font-bold" data-testid="excess-total">{inr(s.excess_paid_total)}</p>
              <p className="text-sm text-muted">{t("notNetted")}</p>
            </Card>
          </div>

          <section aria-labelledby="mo-h">
            <SectionTitle id="mo-h">{t("monthByMonth")}</SectionTitle>
            <div className="hidden overflow-x-auto rounded-xl border border-line bg-white md:block">
              <table className="w-full text-sm">
                <thead className="bg-paper text-xs uppercase text-muted">
                  <tr>
                    <th scope="col" className="px-3 py-2 text-left">{t("month")}</th>
                    <th scope="col" className="px-3 py-2 text-left">{t("status")}</th>
                    <th scope="col" className="px-3 py-2 text-right">GSTR-1</th>
                    <th scope="col" className="px-3 py-2 text-right">GSTR-3B</th>
                    <th scope="col" className="px-3 py-2 text-right">{t("difference")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line" data-testid="outward-rows">
                  {res.rows.map((r) => (
                    <tr key={r.period} title={r.note}>
                      <td className="whitespace-nowrap px-3 py-2 font-medium">{monthLabel(r.period, lang)}</td>
                      <td className="px-3 py-2"><Badge className={CHIP[r.status]}>{label[r.status]}</Badge></td>
                      <td className="whitespace-nowrap px-3 py-2 text-right">{inr(r.gstr1.total)}</td>
                      <td className="whitespace-nowrap px-3 py-2 text-right">{inr(r.gstr3b.total)}</td>
                      <td className={`whitespace-nowrap px-3 py-2 text-right font-semibold ${r.status === "short_paid" ? "text-red-700" : ""}`}>{inr(r.difference.total)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <ul className="space-y-2 md:hidden">
              {res.rows.map((r) => (
                <li key={r.period} className="rounded-xl border border-line bg-white p-3">
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-medium">{monthLabel(r.period, lang)}</span>
                    <Badge className={CHIP[r.status]}>{label[r.status]}</Badge>
                  </div>
                  <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 text-sm">
                    <dt className="text-muted">GSTR-1</dt><dd className="text-right">{inr(r.gstr1.total)}</dd>
                    <dt className="text-muted">GSTR-3B</dt><dd className="text-right">{inr(r.gstr3b.total)}</dd>
                    <dt className="text-muted">{t("difference")}</dt>
                    <dd className={`text-right font-semibold ${r.status === "short_paid" ? "text-red-700" : ""}`}>{inr(r.difference.total)}</dd>
                  </dl>
                </li>
              ))}
            </ul>
          </section>

          {res.next_steps.length > 0 && (
            <Card>
              <SectionTitle>{t("steps")}</SectionTitle>
              <ol className="space-y-2">
                {res.next_steps.map((x, i) => (
                  <li key={i} className="flex gap-3 text-sm">
                    <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-brand text-xs font-bold text-white">{i + 1}</span>
                    <span className="pt-0.5">{step(x)}</span>
                  </li>
                ))}
              </ol>
              {res.citations.length > 0 && (
                <>
                  <h3 className="mb-1 mt-4 text-sm font-semibold">{t("sources")}</h3>
                  <ul className="flex flex-wrap gap-2">
                    {res.citations.map((c, i) => (
                      <li key={i}>
                        <a href={c.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-full border border-line px-3 py-1 text-sm text-brand underline-offset-2 hover:bg-brand-soft hover:underline">
                          {cite(c.label)} <ExternalLink className="h-3 w-3" aria-hidden />
                        </a>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
