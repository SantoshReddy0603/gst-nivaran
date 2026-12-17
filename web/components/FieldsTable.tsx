"use client";
import { useEffect, useState } from "react";
import { Pencil } from "lucide-react";
import type { NoticeExtraction } from "@/lib/types";
import { fmtDate, inr } from "@/lib/utils";
import { tOr, useLang } from "@/lib/i18n";
import { Button, Card, SectionTitle } from "./ui";

const num = (s: string) => (s.trim() === "" || isNaN(Number(s)) ? 0 : Number(s));
const opt = (s: string) => (s.trim() === "" || isNaN(Number(s)) ? null : Number(s));

// share of the seven key details the notice extraction found
function keyFound(n: NoticeExtraction): number {
  return [n.form, n.gstin, n.reference_no, n.issue_date, n.reply_due_date, n.tax_period?.label, n.amounts?.total].filter((v) => v !== null && v !== undefined && v !== "").length;
}

const DISC: Record<string, string> = {
  "ITC claimed in GSTR-3B exceeds ITC available in GSTR-2B": "discItc",
  "Returns not filed for a continuous period of six months": "discNonfiling",
};

export function FieldsTable({ n, onSave, estimateHref }: { n: NoticeExtraction; onSave: (n: NoticeExtraction) => void; estimateHref?: string }) {
  const { t, lang } = useLang();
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
      tax: String(a?.tax ?? ""), interest: String(a?.interest ?? ""), penalty: String(a?.penalty ?? ""), total: String(a?.total ?? ""),
      igst: String(h?.igst ?? 0), cgst: String(h?.cgst ?? 0), sgst: String(h?.sgst ?? 0), cess: String(h?.cess ?? 0),
    });
    setEdit(true);
  }

  useEffect(() => {
    const open = () => {
      start();
      setTimeout(() => document.getElementById("f-due")?.scrollIntoView({ block: "center" }), 50);
    };
    window.addEventListener("edit-notice", open);
    return () => window.removeEventListener("edit-notice", open);
    // start only reads the current notice, which keys this component
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  function save() {
    onSave({
      ...n,
      gstin: f.gstin.trim().toUpperCase() || null,
      reference_no: f.reference_no.trim() || null,
      reply_due_date: f.due || null,
      sections: f.sections.split(",").map((s) => s.trim()).filter(Boolean),
      tax_period: { from: n.tax_period?.from ?? null, to: n.tax_period?.to ?? null, label: f.period.trim() || null },
      amounts: {
        tax: opt(f.tax), interest: opt(f.interest), penalty: opt(f.penalty), total: opt(f.total),
        by_head: { igst: num(f.igst), cgst: num(f.cgst), sgst: num(f.sgst), cess: num(f.cess) },
      },
    });
    setEdit(false);
  }

  const ns = t("notStated");
  const money = (v: number | null | undefined) => (v === null || v === undefined ? ns : inr(v));
  const rows: [string, string, string, string?][] = [
    ["GSTIN", "gstin", n.gstin ?? ns],
    [t("refNo"), "reference_no", n.reference_no ?? ns],
    [t("taxPeriod"), "period", n.tax_period?.label ?? ns],
    [t("issuedOn"), "", n.issue_date ? fmtDate(n.issue_date, lang) : ns],
    [t("replyDue"), "due", n.reply_due_date ? fmtDate(n.reply_due_date, lang) : ns, "date"],
    [t("sections"), "sections", n.sections.join(", ") || ns],
    [t("tax"), "tax", money(a?.tax), "number"],
    [t("interest"), "interest", money(a?.interest), "number"],
    [t("penalty"), "penalty", money(a?.penalty), "number"],
    [t("total"), "total", money(a?.total), "number"],
    ["IGST", "igst", money(h?.igst), "number"],
    ["CGST", "cgst", money(h?.cgst), "number"],
    ["SGST", "sgst", money(h?.sgst), "number"],
    ["Cess", "cess", money(h?.cess), "number"],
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
              {!edit && key === "interest" && estimateHref && a?.interest == null && (
                <>{" "}<a href={estimateHref} className="ml-1 text-xs font-semibold text-brand underline">{t("estimateInterest")}</a></>
              )}
            </dd>
          </div>
        ))}
      </dl>
      {n.discrepancies.length > 0 && (
        <div className="mt-3 rounded-lg bg-accent-soft p-3 text-sm">
          <p className="font-semibold">{t("discrepancy")}</p>
          {n.discrepancies.map((d, i) => (
            <p key={i}>{tOr(t, lang, DISC[d.description] ?? "", d.description)}{d.amount ? ` (${inr(d.amount)})` : ""}</p>
          ))}
        </div>
      )}
      <p className="mt-3 text-xs text-muted" data-testid="key-found">{t("keyFound").replace("{n}", String(keyFound(n)))}</p>
    </Card>
  );
}
