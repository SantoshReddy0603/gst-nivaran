"use client";
import { useMemo } from "react";
import { Download } from "lucide-react";
import { readChecks, supplierRisk, type SupplierRisk } from "@/lib/risk";
import { useNotices } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import { STATUS } from "@/lib/status";
import { toCsv } from "@/lib/csv";
import { download, inr, titleCase } from "@/lib/utils";
import { Badge, Button, Card, EmptyState, LinkButton, PageSkeleton } from "@/components/ui";
import { Stat } from "@/components/NoticeStats";

const saveCsv = (list: SupplierRisk[]) =>
  download("supplier-risk.csv", toCsv([
    ["supplier_gstin", "supplier_name", "itc_at_risk", "invoices", "months", "main_reason"],
    ...list.map((s) => [s.gstin, s.name, s.itc, s.invoices, s.months, STATUS[s.reason].label]),
  ]), "text/csv");

export default function SuppliersPage() {
  const { t } = useLang();
  const notices = useNotices();
  const list = useMemo(() => (notices ? supplierRisk(notices, readChecks()) : null), [notices]);
  if (!list) return <PageSkeleton />;
  const total = list.reduce((a, s) => a + s.itc, 0);
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">{t("navSuppliers")}</h1>
        <p className="mt-1 max-w-2xl text-muted">{t("supIntro")}</p>
      </div>
      {list.length === 0 ? (
        <EmptyState title={t("supNone")} text={t("supNoneSub")}>
          <LinkButton href="/early" variant="accent">{t("dashStart")}</LinkButton>
        </EmptyState>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            <Stat id="sup-total" label={t("supTotal")} value={inr(total)} />
            <Stat id="sup-count" label={t("supCount")} value={String(list.length)} />
          </div>
          <ol className="space-y-3" data-testid="supplier-risk">
            {list.map((s) => (
              <li key={s.key}>
                <Card>
                  <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
                    <div className="min-w-0">
                      <h2 className="font-semibold">{titleCase(s.name) || s.gstin}</h2>
                      <p className="text-sm text-muted">{s.gstin}</p>
                    </div>
                    <div className="sm:text-right">
                      <p className="text-lg font-bold tabular-nums">{inr(s.itc)}</p>
                      <p className="text-sm text-muted">{t("supShare").replace("{p}", String(s.share))}</p>
                    </div>
                  </div>
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-paper" aria-hidden>
                    <div className="h-full rounded-full bg-accent" style={{ width: `${Math.max(2, s.share)}%` }} />
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
                    <span className="text-muted">{t("supReason")}:</span>
                    <Badge className={STATUS[s.reason].cls}>{STATUS[s.reason].label}</Badge>
                    <span className="text-muted">{t("invoices")}: {s.invoices}</span>
                    {s.months > 1 && <Badge className="bg-rose-100 text-rose-900">{t("supRepeat").replace("{n}", String(s.months))}</Badge>}
                    {s.clients > 1 && <Badge className="bg-sky-100 text-sky-900">{t("supClients").replace("{n}", String(s.clients))}</Badge>}
                  </div>
                </Card>
              </li>
            ))}
          </ol>
          <p className="rounded-xl border border-line bg-white p-4 text-sm">{t("supTip")}</p>
          <Button variant="outline" onClick={() => saveCsv(list)}><Download className="h-4 w-4" aria-hidden /> {t("downloadCsv")}</Button>
        </>
      )}
    </div>
  );
}
