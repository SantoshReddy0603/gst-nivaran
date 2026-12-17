"use client";
import { useState } from "react";
import Link from "next/link";
import { Loader2, ShieldAlert, ShieldCheck, TriangleAlert } from "lucide-react";
import { reconcileFiles, sampleReconcile } from "@/lib/api";
import { supplierMessage } from "@/lib/capack";
import { checkSize } from "@/lib/image";
import { saveCheck } from "@/lib/risk";
import { useLang } from "@/lib/i18n";
import { inr, titleCase } from "@/lib/utils";
import type { Reconciliation } from "@/lib/types";
import { FileField } from "@/components/FileField";
import { Stat } from "@/components/NoticeStats";
import { SendLinks } from "@/components/SendLinks";
import { Button, Card, ErrorState, SectionTitle } from "@/components/ui";

const RULE_88D = "https://cleartax.in/s/rule-88d-cgst-itc-mismatch-gstr-2b-vs-gstr-3b";

const LEVEL = {
  risk: { icon: ShieldAlert, title: "earlyRisk", text: "earlyRiskText", cls: "border-red-300 bg-red-50 text-red-900" },
  mid: { icon: TriangleAlert, title: "earlyMid", text: "earlyMidText", cls: "border-amber-300 bg-amber-50 text-amber-900" },
  ok: { icon: ShieldCheck, title: "earlyOk", text: "earlyOkText", cls: "border-emerald-300 bg-emerald-50 text-emerald-900" },
} as const;

function Result({ r }: { r: Reconciliation }) {
  const { t, lang } = useLang();
  const books = r.summary.itc_books.total;
  const in2b = r.summary.itc_2b.total;
  // the automatic notice compares the whole claim with GSTR-2B; the invoices at risk are found one by one
  const extra = Math.max(0, books - in2b);
  const hold = r.rows.reduce((a, x) => a + x.itc_at_risk, 0);
  const late = r.summary.late_claims;
  const level = extra > 0 ? "risk" : hold > 0 ? "mid" : "ok";
  const { icon: Icon, title, text, cls } = LEVEL[level];
  const pct = in2b ? Math.max(0.1, Math.round((extra / in2b) * 1000) / 10) : 100;
  return (
    <div className="space-y-5">
      <div role="status" data-testid="early-result" data-level={level} className={`flex items-start gap-3 rounded-xl border p-4 ${cls}`}>
        <Icon className="mt-0.5 h-6 w-6 shrink-0" aria-hidden />
        <div>
          <p className="text-lg font-bold">{t(title)}</p>
          <p>{t(text).replace("{a}", inr(level === "risk" ? extra : hold)).replace("{p}", String(pct))}</p>
          {level === "risk" && (
            <p className="mt-1 text-sm">{t("earlyLimit")} <a href={RULE_88D} target="_blank" rel="noreferrer" className="font-medium underline">Rule 88D</a></p>
          )}
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Stat id="early-safe" label={t("earlySafe")} value={inr(books - hold)} />
        <Stat id="early-hold" label={t("earlyHold")} value={inr(hold)} red={hold > 0} />
      </div>
      {hold > 0 && (
        <Card>
          <SectionTitle>{t("earlyFix")}</SectionTitle>
          <ol className="list-decimal space-y-1 pl-5">
            <li>{t("earlyStep1")}</li>
            <li>{t("earlyStep2")}</li>
            <li>{t("earlyStep3")}</li>
          </ol>
          <ul className="mt-4 divide-y divide-line border-t border-line" data-testid="early-suppliers">
            {r.suppliers.slice(0, 5).map((s) => (
              <li key={s.gstin} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <span className="min-w-0">
                  <span className="block font-semibold">{titleCase(s.name) || s.gstin}</span>
                  <span className="block text-sm text-muted">{t("itcAtRisk")}: {inr(s.itc_at_risk)} &middot; {t("invoices")}: {s.invoices}</span>
                </span>
                <span className="flex flex-wrap gap-2"><SendLinks msg={supplierMessage(s, "polite", lang === "hi" ? "hi" : "en")} /></span>
              </li>
            ))}
          </ul>
          {late && late.count > 0 && (
            <p className="mt-2 rounded-lg bg-red-50 p-3 text-sm font-medium text-red-900" data-testid="early-late">
              {t("lateClaimsSummary").replace("{n}", String(late.count)).replace("{a}", inr(late.itc))}
            </p>
          )}
          <p className="mt-2 text-sm text-muted">{t("earlySaved")} <Link href="/suppliers" className="font-semibold text-brand underline">{t("navSuppliers")}</Link></p>
        </Card>
      )}
    </div>
  );
}

export default function EarlyPage() {
  const { t } = useLang();
  const [b2, setB2] = useState<File[]>([]);
  const [reg, setReg] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [r, setR] = useState<Reconciliation | null>(null);

  async function run(fn: () => Promise<Reconciliation>) {
    setBusy(true);
    setErr("");
    try {
      const got = await fn();
      saveCheck(got);
      setR(got);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">{t("navEarly")}</h1>
        <p className="mt-1 max-w-2xl text-muted">{t("earlyIntro")}</p>
      </div>
      {r ? (
        <>
          <Result r={r} />
          <Button variant="outline" onClick={() => { setR(null); setB2([]); setReg(null); }}>{t("earlyAgain")}</Button>
        </>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (reg && b2.length) void run(async () => { checkSize([...b2, reg]); return reconcileFiles(b2, reg, null, true); });
          }}
        >
          <Card className="space-y-4">
            <div>
              <label htmlFor="b2" className="mb-1 block text-sm font-semibold">{t("gstr2bLabel")}</label>
              <FileField id="b2" testId="gstr2b-input" multiple accept=".json,.xlsx,application/json" onFiles={setB2} />
            </div>
            <div>
              <label htmlFor="reg" className="mb-1 block text-sm font-semibold">{t("registerLabel")}</label>
              <FileField id="reg" testId="register-input" accept=".xlsx,.csv" onFiles={(f) => setReg(f[0] ?? null)} />
            </div>
            <p className="text-xs text-muted">{t("sizeHint")}</p>
            <div className="flex flex-wrap gap-3">
              <Button type="submit" variant="accent" disabled={busy || !reg || !b2.length}>
                {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} {t("dashStart")}
              </Button>
              <Button type="button" variant="outline" disabled={busy} onClick={() => run(() => sampleReconcile("asmt10-itc", true))}>{t("useSample")}</Button>
            </div>
          </Card>
        </form>
      )}
      {busy && <p role="status" className="text-sm text-muted">{t("matching")}</p>}
      {err && <ErrorState message={err} onRetry={() => setErr("")} title={t("errorTitle")} retryLabel={t("retry")} />}
    </div>
  );
}
