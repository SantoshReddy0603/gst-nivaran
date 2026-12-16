"use client";
import { CalendarPlus, Pencil } from "lucide-react";
import type { NoticeExtraction } from "@/lib/types";
import { daysLeft, fmtDate, inr } from "@/lib/utils";
import { downloadIcs } from "@/lib/ics";
import { tOr, useLang } from "@/lib/i18n";
import { Button, Card } from "./ui";
import { SeverityBadge } from "./SeverityBadge";
import { ModelChip } from "./ModelChip";

export function DaysLeft({ due, big }: { due: string | null; big?: boolean }) {
  const { t, lang } = useLang();
  const d = daysLeft(due);
  if (d === null) return <span className="text-muted">-</span>;
  const urgent = d < 7;
  const label = d < 0 ? `${-d} ${t("overdue")}` : d === 0 ? t("dueToday") : `${d} ${d === 1 ? t("dayLeft") : t("daysLeft")}`;
  return (
    <span
      data-testid="days-left"
      className={`${big ? "text-3xl sm:text-4xl font-bold" : "text-sm font-semibold"} ${urgent ? "text-red-700" : "text-brand"}`}
    >
      {label}
    </span>
  );
}

const editNotice = () => window.dispatchEvent(new Event("edit-notice"));

function AddIt({ label }: { label: string }) {
  return (
    <button onClick={editNotice} className="mt-1 flex min-h-12 w-full cursor-pointer items-center gap-2 rounded-lg border border-dashed border-accent bg-accent-soft p-3 text-left text-sm font-semibold text-accent">
      <Pencil className="h-4 w-4 shrink-0" aria-hidden /> {label}
    </button>
  );
}

export function NoticeHeader({ n }: { n: NoticeExtraction }) {
  const { t, lang } = useLang();
  const d = daysLeft(n.reply_due_date);
  const fake = n.authenticity?.level === "red";
  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-2xl font-bold text-brand">{n.form ?? "Notice"}</span>
        <SeverityBadge severity={n.severity} />
        {n.extracted_by === "mock" && <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-semibold text-accent">Sample</span>}
      </div>
      <ModelChip kind="read" model={n.extracted_by} brief />
      {n.form_title && <p className="text-sm text-muted">{tOr(t, lang, "ft" + (n.form ?? "").replace("-", ""), n.form_title)}</p>}
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          {n.reply_due_date ? (
            <>
              <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("replyBy")} {fmtDate(n.reply_due_date, lang)}</p>
              {fake ? (
                <p className="mt-1 rounded-lg bg-paper p-3 text-sm text-muted">{t("fakeDeadline")}</p>
              ) : (
                <div className={`mt-1 rounded-lg p-3 ${d !== null && d < 7 ? "bg-red-50" : "bg-brand-soft"}`}>
                  <DaysLeft due={n.reply_due_date} big />
                </div>
              )}
            </>
          ) : (
            <>
              <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("replyBy")}</p>
              <AddIt label={t("deadlineMissing")} />
            </>
          )}
          {n.reply_due_date && !fake && (
            <Button variant="outline" size="sm" className="mt-2" onClick={() => downloadIcs({ form: n.form ?? "Notice", due: n.reply_due_date!, ref: n.reference_no })}>
              <CalendarPlus className="h-4 w-4" aria-hidden /> {t("addCalendar")}
            </Button>
          )}
        </div>
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("amountInNotice")}</p>
          {n.amounts?.total != null ? (
            <p className="mt-1 rounded-lg bg-paper p-3 text-3xl font-bold sm:text-4xl">{inr(n.amounts.total)}</p>
          ) : n.form === "REG-17" ? (
            <p className="mt-1 rounded-lg bg-paper p-3 text-sm font-medium text-muted">{t("noAmountReg")}</p>
          ) : (
            <AddIt label={t("amountMissing")} />
          )}
        </div>
      </div>
    </Card>
  );
}
