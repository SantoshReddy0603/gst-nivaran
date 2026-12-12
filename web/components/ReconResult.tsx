"use client";
import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, Download, MessageCircle, Copy, Check } from "lucide-react";
import type { InvoiceStatus, ReconRow, Reconciliation } from "@/lib/types";
import { STATUS, STATUS_ORDER } from "@/lib/status";
import { downloadReconCsv } from "@/lib/csv";
import { fmtDate, inr } from "@/lib/utils";
import { Badge, Button, Card, SectionTitle } from "./ui";

type SortKey = "status" | "supplier_name" | "invoice_no" | "invoice_date" | "itc_at_risk";

function StatusBadge({ s }: { s: InvoiceStatus }) {
  return <Badge className={STATUS[s].cls}>{STATUS[s].label}</Badge>;
}

function CopyButton({ text }: { text: string }) {
  const [ok, setOk] = useState(false);
  return (
    <Button
      variant="outline" size="sm"
      onClick={async () => {
        try { await navigator.clipboard.writeText(text); } catch {}
        setOk(true);
        setTimeout(() => setOk(false), 1800);
      }}
    >
      {ok ? <Check className="h-4 w-4" aria-hidden /> : <Copy className="h-4 w-4" aria-hidden />} {ok ? "Copied" : "Copy"}
    </Button>
  );
}

export function ReconResult({ r, onReset }: { r: Reconciliation; onReset: () => void }) {
  const s = r.summary;
  const [filter, setFilter] = useState<InvoiceStatus | "all">("all");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "itc_at_risk", dir: -1 });

  const rows = useMemo(() => {
    const list = r.rows.filter((x) => filter === "all" || x.status === filter);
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
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">Excess ITC found</p>
          <p className="mt-1 text-2xl font-bold" data-testid="excess">{inr(s.excess_itc)}</p>
        </Card>
        <Card>
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">Amount in notice</p>
          <p className="mt-1 text-2xl font-bold">{inr(s.notice_amount)}</p>
        </Card>
        <Card>
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">Invoices checked</p>
          <p className="mt-1 text-2xl font-bold">{s.books_count} <span className="text-sm font-medium text-muted">in books</span></p>
          <p className="text-sm text-muted">{s.gstr2b_count} in GSTR-2B</p>
        </Card>
      </div>

      <Card>
        <p className="font-semibold" data-testid="explains">Explains {inr(explained)} of {inr(notice)}</p>
        <div className="mt-2 h-4 overflow-hidden rounded-full bg-line" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Share of notice amount explained">
          <div className="h-full rounded-full bg-brand" style={{ width: `${pct}%` }} />
        </div>
        <p className="mt-1 text-sm text-muted">{pct}% of the notice amount traced to specific invoices.</p>
      </Card>

      <section aria-labelledby="inv-h">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <SectionTitle id="inv-h">Invoices</SectionTitle>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" onClick={() => downloadReconCsv(r)}><Download className="h-4 w-4" aria-hidden /> Download CSV</Button>
            <Button variant="ghost" size="sm" onClick={onReset}>Start over</Button>
          </div>
        </div>
        <div className="mb-3 flex flex-wrap gap-2" role="group" aria-label="Filter by status">
          <button onClick={() => setFilter("all")} aria-pressed={filter === "all"} className={`min-h-9 cursor-pointer rounded-full border px-3 text-sm font-medium ${filter === "all" ? "border-brand bg-brand text-white" : "border-line bg-white"}`}>
            All ({r.rows.length})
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
              <tr>{head("status", "Status")}{head("supplier_name", "Supplier")}{head("invoice_no", "Invoice")}{head("invoice_date", "Date")}<th className="px-3 py-2 text-right">Tax</th>{head("itc_at_risk", "ITC at risk", true)}</tr>
            </thead>
            <tbody className="divide-y divide-line" data-testid="invoice-rows">
              {rows.map((x, i) => (
                <tr key={x.invoice_no + i} title={x.note}>
                  <td className="px-3 py-2"><StatusBadge s={x.status} /></td>
                  <td className="px-3 py-2"><p className="font-medium">{x.supplier_name}</p><p className="text-xs text-muted">{x.supplier_gstin}</p>{x.gstr2b_gstin && x.gstr2b_gstin !== x.supplier_gstin && <p className="text-xs text-orange-800">In 2B under {x.gstr2b_gstin}</p>}</td>
                  <td className="px-3 py-2">{x.invoice_no}</td>
                  <td className="whitespace-nowrap px-3 py-2">{fmtDate(x.invoice_date)}</td>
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
                <StatusBadge s={x.status} />
                <span className={`font-semibold ${x.itc_at_risk ? "text-red-700" : "text-muted"}`}>{inr(x.itc_at_risk)}</span>
              </div>
              <p className="mt-2 font-medium">{x.supplier_name}</p>
              {x.gstr2b_gstin && x.gstr2b_gstin !== x.supplier_gstin && <p className="text-xs text-orange-800">Books: {x.supplier_gstin}. GSTR-2B: {x.gstr2b_gstin}</p>}
              <p className="text-xs text-muted">{x.invoice_no} &middot; {fmtDate(x.invoice_date)}</p>
              <p className="mt-1 text-xs text-muted">{x.note}</p>
            </li>
          ))}
        </ul>
      </section>

      {r.suppliers.length > 0 && (
        <section aria-labelledby="sup-h">
          <SectionTitle id="sup-h">Suppliers to follow up</SectionTitle>
          <ul className="space-y-3">
            {r.suppliers.map((sp) => (
              <li key={sp.gstin} className="rounded-xl border border-line bg-white p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="font-semibold">{sp.name}</p>
                    <p className="text-xs text-muted">{sp.gstin} &middot; {sp.invoices} invoice{sp.invoices > 1 ? "s" : ""}</p>
                  </div>
                  <p className="font-bold text-red-700">{inr(sp.itc_at_risk)}</p>
                </div>
                <p className="mt-2 line-clamp-3 rounded-lg bg-paper p-2 text-sm text-muted" title={sp.message}>{sp.message}</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <a
                    href={`https://wa.me/?text=${encodeURIComponent(sp.message)}`} target="_blank" rel="noreferrer"
                    className="inline-flex min-h-9 items-center gap-2 rounded-lg bg-[#1a7f4b] px-3 text-sm font-semibold text-white hover:bg-[#146339]"
                  >
                    <MessageCircle className="h-4 w-4" aria-hidden /> Send on WhatsApp
                  </a>
                  <CopyButton text={sp.message} />
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
