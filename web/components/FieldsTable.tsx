"use client";
import { useState } from "react";
import { Pencil } from "lucide-react";
import type { NoticeExtraction } from "@/lib/types";
import { fmtDate, inr } from "@/lib/utils";
import { useLang } from "@/lib/i18n";
import { Button, Card, SectionTitle } from "./ui";

const num = (s: string) => (s.trim() === "" || isNaN(Number(s)) ? 0 : Number(s));

export function FieldsTable({ n, onSave }: { n: NoticeExtraction; onSave: (n: NoticeExtraction) => void }) {
  const { t } = useLang();
  const [edit, setEdit] = useState(false);
  const [f, setF] = useState<Record<string, string>>({});
  const a = n.amounts;
  const h = a?.by_head;

  function start() {
    setF({
      gstin: n.gstin ?? "",
      reference_no: n.reference_no ?? "",
      period: n.tax_period?.label ?? "",
      due: n.reply_due_date ?? "",
      sections: n.sections.join(", "),
      tax: String(a?.tax ?? 0), interest: String(a?.interest ?? 0), penalty: String(a?.penalty ?? 0), total: String(a?.total ?? 0),
      igst: String(h?.igst ?? 0), cgst: String(h?.cgst ?? 0), sgst: String(h?.sgst ?? 0), cess: String(h?.cess ?? 0),
    });
    setEdit(true);
  }

  function save() {
    onSave({
      ...n,
      gstin: f.gstin.trim().toUpperCase() || null,
      reference_no: f.reference_no.trim() || null,
      reply_due_date: f.due || null,
      sections: f.sections.split(",").map((s) => s.trim()).filter(Boolean),
      tax_period: { from: n.tax_period?.from ?? null, to: n.tax_period?.to ?? null, label: f.period.trim() || null },
      amounts: {
        tax: num(f.tax), interest: num(f.interest), penalty: num(f.penalty), total: num(f.total),
        by_head: { igst: num(f.igst), cgst: num(f.cgst), sgst: num(f.sgst), cess: num(f.cess) },
      },
    });
    setEdit(false);
  }

  const rows: [string, string, string, string?][] = [
    ["GSTIN", "gstin", n.gstin ?? "-"],
    ["Reference no.", "reference_no", n.reference_no ?? "-"],
    ["Tax period", "period", n.tax_period?.label ?? "-"],
    ["Issued on", "", fmtDate(n.issue_date)],
    ["Reply due", "due", fmtDate(n.reply_due_date), "date"],
    ["Sections", "sections", n.sections.join(", ") || "-"],
    ["Tax", "tax", inr(a?.tax), "number"],
    ["Interest", "interest", inr(a?.interest), "number"],
    ["Penalty", "penalty", inr(a?.penalty), "number"],
    ["Total", "total", inr(a?.total), "number"],
    ["IGST", "igst", inr(h?.igst), "number"],
    ["CGST", "cgst", inr(h?.cgst), "number"],
    ["SGST", "sgst", inr(h?.sgst), "number"],
    ["Cess", "cess", inr(h?.cess), "number"],
  ];

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-x-2">
        <SectionTitle>{t("extracted")}</SectionTitle>
        {edit ? (
          <Button size="sm" onClick={save}>{t("done")}</Button>
        ) : (
          <Button size="sm" variant="ghost" onClick={start}><Pencil className="h-4 w-4" aria-hidden /> {t("looksWrong")}</Button>
        )}
      </div>
      <dl className="divide-y divide-line">
        {rows.map(([label, key, val, type]) => (
          <div key={label} className="grid grid-cols-[8rem_1fr] items-center gap-2 py-2 text-sm sm:grid-cols-[12rem_1fr]">
            <dt className="text-muted"><label htmlFor={"f-" + key}>{label}</label></dt>
            <dd className="break-words font-medium">
              {edit && key ? (
                <input
                  id={"f-" + key} type={type ?? "text"} value={f[key]} step="any"
                  onChange={(e) => setF({ ...f, [key]: e.target.value })}
                  className="min-h-10 w-full rounded-md border border-line px-2"
                />
              ) : val}
            </dd>
          </div>
        ))}
      </dl>
      {n.discrepancies.length > 0 && (
        <div className="mt-3 rounded-lg bg-accent-soft p-3 text-sm">
          <p className="font-semibold">Discrepancy</p>
          {n.discrepancies.map((d, i) => (
            <p key={i}>{d.description}{d.amount ? ` (${inr(d.amount)})` : ""}</p>
          ))}
        </div>
      )}
      {n.confidence !== null && (
        <p className="mt-3 text-xs text-muted">Extraction confidence {(n.confidence * 100).toFixed(0)}%. Check the details against your notice.</p>
      )}
    </Card>
  );
}
