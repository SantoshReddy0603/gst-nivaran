"use client";
import { useLang } from "@/lib/i18n";
import { daysLeft, fmtDate, inr } from "@/lib/utils";
import type { StoredNotice } from "@/lib/types";
import { Card } from "./ui";

// filed notices and notices without a date go last
export const dueKey = (n: StoredNotice) => (n.filed || !n.notice.reply_due_date ? "9999" : n.notice.reply_due_date);
export const byDue = (a: StoredNotice, b: StoredNotice) => dueKey(a).localeCompare(dueKey(b)) || b.createdAt - a.createdAt;
export const stakeOf = (list: StoredNotice[]) => list.reduce((a, n) => a + (n.filed ? 0 : n.notice.amounts?.total ?? 0), 0);

export function Stat({ label, value, sub, red, id }: { label: string; value: string; sub?: string; red?: boolean; id: string }) {
  return (
    <Card className="p-4" data-testid={id}>
      <p className="text-sm text-muted">{label}</p>
      <p className={`text-2xl font-bold ${red ? "text-red-700" : "text-ink"}`}>{value}</p>
      {sub && <p className={`text-sm font-semibold ${red ? "text-red-700" : "text-brand"}`}>{sub}</p>}
    </Card>
  );
}

export function NoticeStats({ list }: { list: StoredNotice[] }) {
  const { t, lang } = useLang();
  const open = list.filter((n) => !n.filed);
  const next = open.filter((n) => n.notice.reply_due_date).sort(byDue)[0];
  const d = daysLeft(next?.notice.reply_due_date);
  const when = d === null ? "" : d < 0 ? `${-d} ${t("overdue")}` : d === 0 ? t("dueToday") : `${d} ${d === 1 ? t("dayLeft") : t("daysLeft")}`;
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <Stat id="stat-stake" label={t("statAtStake")} value={inr(stakeOf(list))} />
      <Stat id="stat-next" label={t("statNextDeadline")} value={next ? fmtDate(next.notice.reply_due_date, lang) : "-"} sub={when} red={d !== null && d <= 7} />
      <Stat id="stat-count" label={t("dashOpen")} value={String(open.length)} />
    </div>
  );
}
