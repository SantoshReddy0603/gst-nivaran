"use client";
import { imsReason, rowNote } from "@/lib/reconText";
import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, Download, MessageCircle, Copy, Check } from "lucide-react";
import type { InvoiceStatus, ReconRow, Reconciliation, StoredNotice, SupplierSummary } from "@/lib/types";
import { STATUS, STATUS_ORDER } from "@/lib/status";
import { downloadImsCsv, downloadReconCsv } from "@/lib/csv";
import { supplierMessage, supplierMessages, type Tone } from "@/lib/capack";
import { payFor, payKey } from "@/lib/payNow";
import { updateNotice } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import { download, fmtDate, inr, isoToday, monthLabel, titleCase } from "@/lib/utils";
import { Badge, Button, Card, SectionTitle } from "./ui";

type SortKey = "status" | "supplier_name" | "invoice_no" | "invoice_date" | "itc_at_risk";

function StatusBadge({ s }: { s: InvoiceStatus }) {
  return <Badge className={STATUS[s].cls}>{STATUS[s].label}</Badge>;
}

const IMS = {
  accept: { key: "imsAccept", cls: "bg-emerald-100 text-emerald-900" },
  pending: { key: "imsPending", cls: "bg-amber-100 text-amber-900" },
  reject_or_pending: { key: "imsReject", cls: "bg-rose-100 text-rose-900" },
  none: { key: "imsNone", cls: "bg-slate-100 text-slate-700" },
} as const;

function ImsBadge({ x }: { x: ReconRow }) {
  const { t } = useLang();
  if (!x.ims) return null;
  const k = IMS[x.ims.action];
  return <Badge className={k.cls} title={imsReason(t, x)} data-testid="ims-action">{t(k.key)}</Badge>;
}

function DocBadge({ x }: { x: ReconRow }) {
  const { t } = useLang();
  return x.doc_type ? <Badge className="bg-slate-100 text-slate-800">{x.doc_type === "cn" ? t("cnBadge") : t("dnBadge")}</Badge> : null;
}

const CN_ADVISORY = "https://www.mahagst.gov.in/public/uploads/gstnadvisory/1760528794_371%20Advisory%20New%20Changes%20in%20Invoice%20Management%20System%20(IMS).pdf";

function ImsPanel({ r }: { r: Reconciliation }) {
  const { t } = useLang();
  const i = r.ims;
  if (!i) return null;
  const cnPending = r.rows.some((x) => x.doc_type === "cn" && x.ims?.action.includes("pending"));
  const line = t("imsLine").replace("{a}", String(i.counts.accept)).replace("{p}", String(i.counts.pending)).replace("{r}", String(i.counts.reject_or_pending));
  return (
    <Card data-testid="ims">
      <SectionTitle>{t("imsTitle")}</SectionTitle>
      <p className="text-sm">{line}</p>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button variant="outline" size="sm" data-testid="ims-csv" onClick={() => downloadImsCsv(r)}><Download className="h-4 w-4" aria-hidden /> {t("imsDownload")}</Button>
        <a href={i.citation.url} target="_blank" rel="noreferrer" className="text-sm font-medium text-brand underline">{i.citation.label}</a>
      </div>
      {cnPending && (
        <p data-testid="ims-cn" className="mt-3 text-sm text-muted">
          {t("imsCnNote")} <a href={CN_ADVISORY} target="_blank" rel="noreferrer" className="font-medium text-brand underline">GSTN advisory, 23 Sep 2025</a>
        </p>
      )}
    </Card>
  );
}

function NotChecked({ r }: { r: Reconciliation }) {
  const { t, lang } = useLang();
  if (!r.not_checked?.length) return null;
  return (
    <Card data-testid="not-checked">
      <SectionTitle>{t("ncTitle")}</SectionTitle>
      <p className="text-sm text-muted">{t("ncBody")}</p>
      <ul className="mt-2 divide-y divide-line text-sm">
        {r.not_checked.map((x, i) => (
          <li key={i} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <span><Badge className="mr-2 bg-slate-100 text-slate-800">{t(x.section === "isd" ? "ncIsd" : "ncImpg")}</Badge>{x.doc_no} &middot; {x.gstin} &middot; {fmtDate(x.doc_date, lang)}</span>
            <span className="font-semibold">{inr(x.tax)}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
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

function SupplierMsg({ msg }: { msg: string }) {
  const { t } = useLang();
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-2 rounded-lg bg-paper p-2 text-sm text-muted">
      <p data-testid="supplier-message" className={open ? "whitespace-pre-line" : "line-clamp-3"}>{msg}</p>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="mt-1 cursor-pointer text-xs font-semibold text-brand underline">
        {open ? t("showLess") : t("showMore")}
      </button>
    </div>
  );
}

// What the DRC-03 tax leaves open of the tax the notice asks for.
function DemandOffset({ demand, tax }: { demand: number; tax: number }) {
  const { t } = useLang();
  const covered = Math.min(demand, tax);
  const over = tax - covered;
  return (
    <div data-testid="pay-offset" className="mt-3 rounded-lg bg-paper p-3 text-sm">
      <dl className="space-y-1">
        {([["amountInNotice", inr(demand)], ["payOffPaid", `- ${inr(covered)}`], ["payOffLeft", inr(demand - covered)]] as const).map(([k, v]) => (
          <div key={k} className={`flex justify-between gap-3 ${k === "payOffLeft" ? "border-t border-line pt-1 font-bold" : ""}`}>
            <dt>{t(k)}</dt><dd className="shrink-0 tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>
      {over >= 0.01 && <p className="mt-2 text-muted">{t("payOffOver").replace("{x}", inr(over))}</p>}
      <p className="mt-2 text-muted">{t("payOffNote")}</p>
    </div>
  );
}

function PayNowPanel({ r, p }: { r: Reconciliation; p: Reconciliation["pay_now"] }) {
  const { t } = useLang();
  const [copied, setCopied] = useState(false);
  if (!p || !r.pay_now || r.pay_now.total <= 0) return null;
  const text = p.heads.map((h) => `${h.head.toUpperCase()}\t${h.tax.toFixed(2)}\t${h.interest.toFixed(2)}`).join("\n");
  return (
    <Card data-testid="pay-now">
      <SectionTitle>{t("payNowTitle")}</SectionTitle>
      <p className="mt-1 text-sm text-muted">{t("payNowIntro").replace("{f}", p.form)}</p>
      <ul className="mt-3 space-y-2 sm:hidden">
        {[...p.heads.map((h) => ({ k: h.head, tax: h.tax, interest: h.interest, total: h.total })), { k: "total", tax: p.tax, interest: p.interest, total: p.total }].map((h) => (
          <li key={h.k} className={`rounded-lg border border-line p-3 text-sm ${h.k === "total" ? "bg-paper font-bold" : ""}`}>
            <p className="font-semibold uppercase">{h.k === "total" ? t("payNowTotal") : h.k}</p>
            {([["payNowTax", h.tax], ["payNowInterest", h.interest], ["payNowTotal", h.total]] as const).map(([k, v]) => (
              <p key={k} className="flex justify-between gap-2"><span className="text-muted">{t(k)}</span><span className="whitespace-nowrap">{inr(v)}</span></p>
            ))}
          </li>
        ))}
      </ul>
      <div className="mt-3 hidden overflow-x-auto sm:block">
        <table className="w-full text-sm">
          <thead className="bg-paper text-xs uppercase text-muted">
            <tr>
              <th scope="col" className="px-3 py-2 text-left">{t("payNowHead")}</th>
              <th scope="col" className="px-3 py-2 text-right">{t("payNowTax")}</th>
              <th scope="col" className="px-3 py-2 text-right">{t("payNowInterest")}</th>
              <th scope="col" className="px-3 py-2 text-right">{t("payNowTotal")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {p.heads.map((h) => (
              <tr key={h.head}>
                <td className="px-3 py-2 font-medium uppercase">{h.head}</td>
                <td className="px-3 py-2 text-right">{inr(h.tax)}</td>
                <td className="px-3 py-2 text-right">{inr(h.interest)}</td>
                <td className="px-3 py-2 text-right font-semibold">{inr(h.total)}</td>
              </tr>
            ))}
            <tr className="bg-paper font-bold">
              <td className="px-3 py-2">{t("payNowTotal")}</td>
              <td className="px-3 py-2 text-right">{inr(p.tax)}</td>
              <td className="px-3 py-2 text-right">{inr(p.interest)}</td>
              <td className="px-3 py-2 text-right">{inr(p.total)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      {r.summary.notice_amount != null && r.summary.notice_amount > 0 && <DemandOffset demand={r.summary.notice_amount} tax={p.tax} />}
      <p className="mt-3 text-sm text-muted">{t("payNowSaving").replace("{n}", String(p.wait_days)).replace("{a}", inr(p.wait_extra))}</p>
      <div className="mt-3">
        <Button
          variant="outline"
          size="sm"
          onClick={async () => {
            try { await navigator.clipboard.writeText(text); } catch {}
            setCopied(true);
          }}
        >
          {copied ? <Check className="h-4 w-4" aria-hidden /> : <Copy className="h-4 w-4" aria-hidden />} {copied ? t("payNowCopied") : t("payNowCopy")}
        </Button>
      </div>
      <p className="mt-2 text-xs text-muted">{t("payNowNote")}</p>
    </Card>
  );
}

function InterestPanel({ r }: { r: Reconciliation }) {
  const { t, lang } = useLang();
  const i = r.interest;
  if (!i) return null;
  const rows: [string, number, number][] = [[t("interestAtRate").replace("{r}", String(i.rate)), i.totals.interest, i.pay_later.extra]];
  const basis = { claim_period: "interestBasisClaim", invoice_month: "interestBasisInvoice", mixed: "interestBasisMixed" } as const;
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
            <strong>{t("interestUsedOnly")}</strong> {t(basis[i.basis])} {t("interestEstimate")} {t("interestQrmp")}{" "}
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
  const title = sp.risk_share !== undefined ? t("riskPct").replace("{p}", String(Math.round(sp.risk_share * 100))) : undefined;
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
  const [tone, setTone] = useState<Tone>("polite");
  const [mlang, setMlang] = useState<"en" | "hi">("en");
  const [off, setOff] = useState<Set<string>>(new Set());
  const pay = useMemo(() => payFor(r, off), [r, off]);
  const payable = useMemo(() => new Set(r.interest?.lines.map((l) => payKey(l.supplier_gstin, l.invoice_no))), [r.interest]);
  const toggle = (x: ReconRow) => {
    const k = payKey(x.supplier_gstin, x.invoice_no);
    setOff((o) => { const n = new Set(o); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  };
  const accept = (x: ReconRow) => payable.has(payKey(x.supplier_gstin, x.invoice_no)) && (
    <label className="inline-flex cursor-pointer items-center gap-1 text-xs font-medium text-muted">
      <input type="checkbox" data-testid="pay-accept" className="h-4 w-4" checked={!off.has(payKey(x.supplier_gstin, x.invoice_no))} onChange={() => toggle(x)} />
      {t("payAccept")}
    </label>
  );
  const allMessages = supplierMessages(r, tone, mlang);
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
      <button className="inline-flex cursor-pointer items-center gap-1 font-semibold uppercase" onClick={() => setSort({ key, dir: sort.key === key ? (sort.dir === 1 ? -1 : 1) : 1 })}>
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

      <Card data-testid="todo">
        <SectionTitle>{t("todoTitle")}</SectionTitle>
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm">
          {pay && pay.total > 0 && <li data-testid="todo-pay">{t("todoPay").replace("{a}", inr(pay.total)).replace("{f}", pay.form)}</li>}
          {r.suppliers.length > 0 && <li>{t("todoChase").replace("{n}", String(r.suppliers.length))}</li>}
          <li>{t("todoReply").replace("{a}", inr(explained))}</li>
        </ol>
      </Card>

      {s.late_claims && s.late_claims.count > 0 && (
        <button type="button" onClick={() => setFilter("late_claim")} data-testid="late-claims" className="block w-full cursor-pointer rounded-lg bg-red-50 p-3 text-left text-sm font-medium text-red-900 hover:bg-red-100">
          {t("lateClaimsSummary").replace("{n}", String(s.late_claims.count)).replace("{a}", inr(s.late_claims.itc))}
        </button>
      )}

      <ImsPanel r={r} />
      <NotChecked r={r} />
      <InterestPanel r={r} />
      <PayNowPanel r={r} p={pay} />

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
              <tr>{head("status", t("status"))}{head("supplier_name", t("supplier"))}{head("invoice_no", t("invoice"))}{head("invoice_date", t("date"))}<th className="px-3 py-2 text-right">{t("tax")}</th><th className="px-3 py-2 text-left">{t("imsColumn")}</th><th className="px-3 py-2 text-left">{t("payAccept")}</th>{head("itc_at_risk", t("itcAtRisk"), true)}</tr>
            </thead>
            <tbody className="divide-y divide-line" data-testid="invoice-rows">
              {rows.map((x, i) => (
                <tr key={x.invoice_no + i} title={rowNote(t, x)}>
                  <td className="px-3 py-2"><div className="flex flex-wrap gap-1"><StatusBadge s={x.status} /><DocBadge x={x} /><LateClaim x={x} /></div></td>
                  <td className="px-3 py-2"><p className="font-medium">{titleCase(x.supplier_name)}</p><p className="text-xs text-muted">{x.supplier_gstin}</p>{x.gstr2b_gstin && x.gstr2b_gstin !== x.supplier_gstin && <p className="text-xs text-orange-800">In 2B under {x.gstr2b_gstin}</p>}</td>
                  <td className="px-3 py-2">{x.invoice_no}</td>
                  <td className="whitespace-nowrap px-3 py-2">{fmtDate(x.invoice_date, lang)}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-right">{inr(cell(x) ? cell(x)!.igst + cell(x)!.cgst + cell(x)!.sgst + cell(x)!.cess : 0)}</td>
                  <td className="px-3 py-2"><ImsBadge x={x} /></td>
                  <td className="px-3 py-2">{accept(x)}</td>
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
                <div className="flex flex-wrap gap-1"><StatusBadge s={x.status} /><DocBadge x={x} /><LateClaim x={x} /><ImsBadge x={x} /></div>
                <span className={`font-semibold ${x.itc_at_risk ? "text-red-700" : "text-muted"}`}>{inr(x.itc_at_risk)}</span>
              </div>
              <p className="mt-2 font-medium">{titleCase(x.supplier_name)}</p>
              {x.gstr2b_gstin && x.gstr2b_gstin !== x.supplier_gstin && <p className="text-xs text-orange-800">Books: {x.supplier_gstin}. GSTR-2B: {x.gstr2b_gstin}</p>}
              <p className="text-xs text-muted">{x.invoice_no} &middot; {fmtDate(x.invoice_date, lang)}</p>
              <p className="mt-1 text-xs text-muted">{rowNote(t, x)}</p>
              {accept(x) && <p className="mt-2">{accept(x)}</p>}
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
          <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
            <label className="flex items-center gap-2 font-medium">{t("msgTone")}
              <select value={tone} onChange={(e) => setTone(e.target.value as Tone)} data-testid="msg-tone" className="min-h-9 rounded-md border border-line bg-white px-2">
                <option value="polite">{t("tonePolite")}</option>
                <option value="firm">{t("toneFirm")}</option>
              </select>
            </label>
            <label className="flex items-center gap-2 font-medium">{t("msgLang")}
              <select value={mlang} onChange={(e) => setMlang(e.target.value as "en" | "hi")} data-testid="msg-lang" className="min-h-9 rounded-md border border-line bg-white px-2">
                <option value="en">English</option>
                <option value="hi">हिन्दी</option>
              </select>
            </label>
          </div>
          <ul className="space-y-3">
            {r.suppliers.map((sp) => {
              const f = followups[sp.gstin];
              const msg = supplierMessage(sp, tone, mlang);
              return (
                <li key={sp.gstin} className="rounded-xl border border-line bg-white p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="flex flex-wrap items-center gap-2 font-semibold">{titleCase(sp.name)} <RiskBadge sp={sp} /></p>
                      <p className="text-xs text-muted">{(sp.gstins ?? [sp.gstin]).join(", ")} &middot; {sp.invoices} {sp.invoices > 1 ? t("invoices") : t("invoice")}</p>
                    </div>
                    <p className="font-bold text-red-700">{inr(sp.itc_at_risk)}</p>
                  </div>
                  <SupplierMsg msg={msg} />
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <a
                      href={`https://wa.me/?text=${encodeURIComponent(msg)}`} target="_blank" rel="noreferrer"
                      onClick={() => markSent(sp.gstin)}
                      className="inline-flex min-h-9 items-center gap-2 rounded-lg bg-[#1a7f4b] px-3 text-sm font-semibold text-white hover:bg-[#146339]"
                    >
                      <MessageCircle className="h-4 w-4" aria-hidden /> {t("sendWhatsapp")}
                    </a>
                    <CopyButton text={msg} label={t("copy")} done={t("copied")} onCopy={() => markSent(sp.gstin)} />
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
