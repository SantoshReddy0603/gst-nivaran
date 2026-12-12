"use client";
import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, Download, MessageCircle, Copy, Check } from "lucide-react";
import type { InvoiceStatus, ReconRow, Reconciliation, StoredNotice, SupplierSummary } from "@/lib/types";
import { STATUS, STATUS_ORDER } from "@/lib/status";
import { downloadReconCsv } from "@/lib/csv";
import { supplierMessages } from "@/lib/capack";
import { updateNotice } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import { download, fmtDate, inr, isoToday, monthLabel } from "@/lib/utils";
import { Badge, Button, Card, SectionTitle } from "./ui";

type SortKey = "status" | "supplier_name" | "invoice_no" | "invoice_date" | "itc_at_risk";

function StatusBadge({ s }: { s: InvoiceStatus }) {
  return <Badge className={STATUS[s].cls}>{STATUS[s].label}</Badge>;
}

function CopyButton({ text, label, done, onCopy }: { text: string; label: string; done: string; onCopy?: () => void }) {
  const [ok, setOk] = useState(false);
  return (
    <Button
      variant="outline" size="sm"
      onClick={async () => {
        try { await navigator.clipboard.writeText(text); } catch {}
        onCopy?.();
        setOk(true);
        setTimeout(() => setOk(false), 1800);
      }}
    >
      {ok ? <Check className="h-4 w-4" aria-hidden /> : <Copy className="h-4 w-4" aria-hidden />} {ok ? done : label}
    </Button>
  );
}

const RISK = {
  high: { key: "riskHigh", cls: "bg-rose-100 text-rose-900" },
  medium: { key: "riskMedium", cls: "bg-amber-100 text-amber-900" },
  low: { key: "riskLow", cls: "bg-emerald-100 text-emerald-900" },
} as const;

function LateClaim({ x }: { x: ReconRow }) {
  const { t, lang } = useLang();
  if (!x.late_claim) return null;
  const p = monthLabel(x.late_claim.claimed_in, lang);
  return <Badge className="bg-red-100 text-red-900" title={t("lateClaimNote").replace("{p}", p)}>{t("lateClaim")}</Badge>;
}

function InterestPanel({ r }: { r: Reconciliation }) {
  const { t, lang } = useLang();
  const i = r.interest;
  if (!i) return null;
  const rows: [string, number, number][] = [
    [t("interestAt18"), i.totals.interest_18, i.pay_later.extra_18],
    [t("interestAt24"), i.totals.interest_24, i.pay_later.extra_24],
  ];
  return (
    <Card data-testid="interest">
      <SectionTitle>{t("interestTitle")}</SectionTitle>
      {i.lines.length === 0 ? (
        <p className="mt-2 text-sm text-muted">{t("interestNone")}</p>
      ) : (
        <>
          <p className="mt-1 text-sm text-muted">{t("interestIntro").replace("{d}", fmtDate(i.as_of, lang))}</p>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-paper text-xs uppercase text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 text-left">{t("interestRate")}</th>
                  <th scope="col" className="px-3 py-2 text-right">{t("interestPayNow")}</th>
                  <th scope="col" className="px-3 py-2 text-right">{t("interestPayLater").replace("{n}", String(i.pay_later.days))}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map(([label, now, extra]) => (
                  <tr key={label}>
                    <td className="px-3 py-2 font-medium">{label}</td>
                    <td className="whitespace-nowrap px-3 py-2 text-right font-semibold">{inr(now)}</td>
                    <td className="px-3 py-2 text-right">
                      <span className="whitespace-nowrap font-semibold">{inr(now + extra)}</span>
                      <span className="block text-xs text-muted">{t("interestMore").replace("{a}", inr(extra))}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-sm text-muted">
            {t("interestDisputed")}{" "}
            <a href={i.citation.url} target="_blank" rel="noreferrer" className="font-medium text-brand underline">{i.citation.label}</a>
          </p>
        </>
      )}
    </Card>
  );
}

function RiskBadge({ sp }: { sp: SupplierSummary }) {
  const { t } = useLang();
  if (!sp.risk) return null;
  const k = RISK[sp.risk];
  const title = sp.invoices_total ? t("riskShare").replace("{a}", String(sp.invoices)).replace("{b}", String(sp.invoices_total)) : undefined;
  return <Badge className={k.cls} title={title}>{t(k.key)}</Badge>;
}

const FOLLOW_UP_DAYS = 3;

export function ReconResult({ r, onReset, id, followups = {} }: {
  r: Reconciliation; onReset: () => void; id: string; followups?: NonNullable<StoredNotice["followups"]>;
}) {
  const { t, lang } = useLang();
  const s = r.summary;
  const setFollow = (gstin: string, v: { sentOn: string; followUp: string } | null) => {
    const next = { ...followups };
    if (v) next[gstin] = v;
    else delete next[gstin];
    updateNotice(id, { followups: next });
  };
  const markSent = (gstin: string) => {
    if (!followups[gstin]) setFollow(gstin, { sentOn: isoToday(), followUp: isoToday(FOLLOW_UP_DAYS) });
  };
  const allMessages = supplierMessages(r);
  const issueCount = r.rows.filter((x) => x.status !== "matched").length;
  const [filter, setFilter] = useState<InvoiceStatus | "all" | "issues">(issueCount > 0 ? "issues" : "all");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "itc_at_risk", dir: -1 });

  const rows = useMemo(() => {
    const list = r.rows.filter((x) => filter === "all" || (filter === "issues" ? x.status !== "matched" : x.status === filter));
    return [...list].sort((a, b) => {
      const av = a[sort.key], bv = b[sort.key];
      const c = typeof av === "number" && typeof bv === "number" ? av - bv : String(av).localeCompare(String(bv));
      return c * sort.dir;
    });
  }, [r.rows, filter, sort]);

  const notice = s.notice_amount ?? s.excess_itc;
  const explained = s.explained_amount ?? 0;
  const pct = notice > 0 ? Math.min(100, Math.round((explained / notice) * 100)) : 0;

  const head = (key: SortKey, label: string, right?: boolean) => (
    <th scope="col" aria-sort={sort.key === key ? (sort.dir === 1 ? "ascending" : "descending") : "none"} className={`px-3 py-2 ${right ? "text-right" : "text-left"}`}>
      <button className="inline-flex cursor-pointer items-center gap-1 font-semibold" onClick={() => setSort({ key, dir: sort.key === key ? (sort.dir === 1 ? -1 : 1) : 1 })}>
        {label}
        {sort.key === key && (sort.dir === 1 ? <ArrowUp className="h-3 w-3" aria-hidden /> : <ArrowDown className="h-3 w-3" aria-hidden />)}
      </button>
    </th>
  );

  const cell = (x: ReconRow) => x.books ?? x.gstr2b;

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-3">
        <Card>
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("excessFound")}</p>
          <p className="mt-1 text-2xl font-bold" data-testid="excess">{inr(s.excess_itc)}</p>
        </Card>
        <Card>
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("amountInNotice")}</p>
          <p className="mt-1 text-2xl font-bold">{inr(s.notice_amount)}</p>
        </Card>
        <Card>
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("invoicesChecked")}</p>
          <p className="mt-1 text-2xl font-bold">{s.books_count} <span className="text-sm font-medium text-muted">{t("inBooks")}</span></p>
          <p className="text-sm text-muted">{s.gstr2b_count} {t("inGstr2b")}</p>
        </Card>
      </div>

      <Card>
        <p className="font-semibold" data-testid="explains">{t("explainsOf").replace("{a}", inr(explained)).replace("{b}", inr(notice))}</p>
        <div className="mt-2 h-4 overflow-hidden rounded-full bg-line" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Share of notice amount explained">
          <div className="h-full rounded-full bg-brand" style={{ width: `${pct}%` }} />
        </div>
        <p className="mt-1 text-sm text-muted">{t("tracedPct").replace("{p}", String(pct))}</p>
      </Card>

      {s.late_claims && s.late_claims.count > 0 && (
        <p className="rounded-lg bg-red-50 p-3 text-sm font-medium text-red-900" data-testid="late-claims">
          {t("lateClaimsSummary").replace("{n}", String(s.late_claims.count)).replace("{a}", inr(s.late_claims.itc))}
        </p>
      )}

      <InterestPanel r={r} />

      <section aria-labelledby="inv-h">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <SectionTitle id="inv-h">{t("invoices")}</SectionTitle>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" onClick={() => downloadReconCsv(r)}><Download className="h-4 w-4" aria-hidden /> {t("downloadCsv")}</Button>
            <Button variant="ghost" size="sm" onClick={onReset}>{t("startOver")}</Button>
          </div>
        </div>
        <div className="mb-3 flex flex-wrap gap-2" role="group" aria-label="Filter by status">
          <button onClick={() => setFilter("issues")} aria-pressed={filter === "issues"} data-testid="chip-issues" className={`min-h-9 cursor-pointer rounded-full border px-3 text-sm font-medium ${filter === "issues" ? "border-brand bg-brand text-white" : "border-line bg-white"}`}>
            {t("needsAttention")} ({issueCount})
          </button>
          <button onClick={() => setFilter("all")} aria-pressed={filter === "all"} className={`min-h-9 cursor-pointer rounded-full border px-3 text-sm font-medium ${filter === "all" ? "border-brand bg-brand text-white" : "border-line bg-white"}`}>
            {t("all")} ({r.rows.length})
          </button>
          {STATUS_ORDER.filter((k) => s.counts[k]).map((k) => (
            <button key={k} onClick={() => setFilter(k)} aria-pressed={filter === k} data-testid={`chip-${k}`} className={`min-h-9 cursor-pointer rounded-full border px-3 text-sm font-medium ${filter === k ? "border-brand bg-brand text-white" : "border-line bg-white"}`}>
              {STATUS[k].label} ({s.counts[k]})
            </button>
          ))}
        </div>

        <div className="hidden overflow-x-auto rounded-xl border border-line bg-white md:block">
          <table className="w-full text-sm">
            <thead className="bg-paper text-xs uppercase text-muted">
              <tr>{head("status", t("status"))}{head("supplier_name", t("supplier"))}{head("invoice_no", t("invoice"))}{head("invoice_date", t("date"))}<th className="px-3 py-2 text-right">{t("tax")}</th>{head("itc_at_risk", t("itcAtRisk"), true)}</tr>
            </thead>
            <tbody className="divide-y divide-line" data-testid="invoice-rows">
              {rows.map((x, i) => (
                <tr key={x.invoice_no + i} title={x.note}>
                  <td className="px-3 py-2"><div className="flex flex-wrap gap-1"><StatusBadge s={x.status} /><LateClaim x={x} /></div></td>
                  <td className="px-3 py-2"><p className="font-medium">{x.supplier_name}</p><p className="text-xs text-muted">{x.supplier_gstin}</p>{x.gstr2b_gstin && x.gstr2b_gstin !== x.supplier_gstin && <p className="text-xs text-orange-800">In 2B under {x.gstr2b_gstin}</p>}</td>
                  <td className="px-3 py-2">{x.invoice_no}</td>
                  <td className="whitespace-nowrap px-3 py-2">{fmtDate(x.invoice_date, lang)}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-right">{inr(cell(x) ? cell(x)!.igst + cell(x)!.cgst + cell(x)!.sgst + cell(x)!.cess : 0)}</td>
                  <td className={`whitespace-nowrap px-3 py-2 text-right font-semibold ${x.itc_at_risk ? "text-red-700" : ""}`}>{inr(x.itc_at_risk)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <ul className="space-y-2 md:hidden">
          {rows.map((x, i) => (
            <li key={x.invoice_no + i} className="rounded-xl border border-line bg-white p-3">
              <div className="flex items-start justify-between gap-2">
                <div className="flex flex-wrap gap-1"><StatusBadge s={x.status} /><LateClaim x={x} /></div>
                <span className={`font-semibold ${x.itc_at_risk ? "text-red-700" : "text-muted"}`}>{inr(x.itc_at_risk)}</span>
              </div>
              <p className="mt-2 font-medium">{x.supplier_name}</p>
              {x.gstr2b_gstin && x.gstr2b_gstin !== x.supplier_gstin && <p className="text-xs text-orange-800">Books: {x.supplier_gstin}. GSTR-2B: {x.gstr2b_gstin}</p>}
              <p className="text-xs text-muted">{x.invoice_no} &middot; {fmtDate(x.invoice_date, lang)}</p>
              <p className="mt-1 text-xs text-muted">{x.note}</p>
            </li>
          ))}
        </ul>
      </section>

      {r.suppliers.length > 0 && (
        <section aria-labelledby="sup-h">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <SectionTitle id="sup-h">{t("suppliersFollow")}</SectionTitle>
            <div className="flex flex-wrap gap-2">
              <CopyButton text={allMessages} label={t("copyAll")} done={t("copied")} />
              <Button variant="outline" size="sm" data-testid="download-all" onClick={() => download("supplier-messages.txt", allMessages)}>
                <Download className="h-4 w-4" aria-hidden /> {t("downloadAll")}
              </Button>
            </div>
          </div>
          <p className="mb-3 text-sm text-muted">{t("messageAllHint")}</p>
          <ul className="space-y-3">
            {r.suppliers.map((sp) => {
              const f = followups[sp.gstin];
              return (
                <li key={sp.gstin} className="rounded-xl border border-line bg-white p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="flex flex-wrap items-center gap-2 font-semibold">{sp.name} <RiskBadge sp={sp} /></p>
                      <p className="text-xs text-muted">{sp.gstin} &middot; {sp.invoices} {sp.invoices > 1 ? t("invoices") : t("invoice")}</p>
                    </div>
                    <p className="font-bold text-red-700">{inr(sp.itc_at_risk)}</p>
                  </div>
                  <p className="mt-2 line-clamp-3 rounded-lg bg-paper p-2 text-sm text-muted" title={sp.message}>{sp.message}</p>
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <a
                      href={`https://wa.me/?text=${encodeURIComponent(sp.message)}`} target="_blank" rel="noreferrer"
                      onClick={() => markSent(sp.gstin)}
                      className="inline-flex min-h-9 items-center gap-2 rounded-lg bg-[#1a7f4b] px-3 text-sm font-semibold text-white hover:bg-[#146339]"
                    >
                      <MessageCircle className="h-4 w-4" aria-hidden /> {t("sendWhatsapp")}
                    </a>
                    <CopyButton text={sp.message} label={t("copy")} done={t("copied")} onCopy={() => markSent(sp.gstin)} />
                    <Button
                      variant={f ? "primary" : "outline"} size="sm" aria-pressed={!!f} data-testid={`sent-${sp.gstin}`}
                      onClick={() => setFollow(sp.gstin, f ? null : { sentOn: isoToday(), followUp: isoToday(FOLLOW_UP_DAYS) })}
                    >
                      {f && <Check className="h-4 w-4" aria-hidden />} {f ? t("sent") : t("markSent")}
                    </Button>
                  </div>
                  {f && (
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
                      <span className="text-muted">{t("sentOn")} {fmtDate(f.sentOn, lang)}.</span>
                      <label htmlFor={`fu-${sp.gstin}`} className="font-medium">{t("followUpBy")}</label>
                      <input
                        id={`fu-${sp.gstin}`} type="date" value={f.followUp} min={isoToday()}
                        onChange={(e) => e.target.value && setFollow(sp.gstin, { ...f, followUp: e.target.value })}
                        className="min-h-9 rounded-md border border-line px-2"
                      />
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}
