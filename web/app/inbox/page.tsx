"use client";
import Link from "next/link";
import { Trash2 } from "lucide-react";
import { deleteNotice, statusOf, updateNotice, useNotices } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import { daysLeft, fmtDate, inr } from "@/lib/utils";
import type { NoticeStatus, StoredNotice } from "@/lib/types";
import { Badge, Button, Card, EmptyState, LinkButton, PageSkeleton } from "@/components/ui";
import { DaysLeft } from "@/components/NoticeHeader";
import { SeverityBadge } from "@/components/SeverityBadge";

const CLS: Record<NoticeStatus, string> = {
  new: "bg-sky-100 text-sky-900",
  reconciled: "bg-violet-100 text-violet-900",
  drafted: "bg-amber-100 text-amber-900",
  filed: "bg-emerald-100 text-emerald-900",
};

function Followups({ n }: { n: StoredNotice }) {
  const { t, lang } = useLang();
  const total = n.reconciliation?.suppliers.length ?? 0;
  if (!total) return null;
  const f = Object.values(n.followups ?? {});
  const next = f.map((x) => x.followUp).sort()[0];
  return (
    <p className="mt-1 text-sm text-muted" data-testid="followups">
      {t("suppliersMessaged").replace("{n}", String(f.length)).replace("{m}", String(total))}
      {next && <> &middot; {t("nextFollowUp")} {fmtDate(next, lang)}</>}
    </p>
  );
}

const dueKey = (n: StoredNotice) => (n.filed || !n.notice.reply_due_date ? "9999" : n.notice.reply_due_date);

function Stat({ label, value, sub, red, id }: { label: string; value: string; sub?: string; red?: boolean; id: string }) {
  return (
    <Card className="p-4" data-testid={id}>
      <p className="text-sm text-muted">{label}</p>
      <p className={`text-2xl font-bold ${red ? "text-red-700" : "text-ink"}`}>{value}</p>
      {sub && <p className={`text-sm font-semibold ${red ? "text-red-700" : "text-brand"}`}>{sub}</p>}
    </Card>
  );
}

function Summary({ list }: { list: StoredNotice[] }) {
  const { t, lang } = useLang();
  const open = list.filter((n) => !n.filed);
  const stake = open.reduce((a, n) => a + (n.notice.amounts?.total ?? 0), 0);
  const next = open.filter((n) => n.notice.reply_due_date).sort((a, b) => dueKey(a).localeCompare(dueKey(b)))[0];
  const d = daysLeft(next?.notice.reply_due_date);
  const when = d === null ? "" : d < 0 ? `${-d} ${t("overdue")}` : d === 0 ? t("dueToday") : `${d} ${d === 1 ? t("dayLeft") : t("daysLeft")}`;
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <Stat id="stat-stake" label={t("statAtStake")} value={inr(stake)} />
      <Stat id="stat-next" label={t("statNextDeadline")} value={next ? fmtDate(next.notice.reply_due_date, lang) : "-"} sub={when} red={d !== null && d <= 7} />
      <Stat id="stat-count" label={t("statNotices")} value={String(list.length)} />
    </div>
  );
}

export default function Inbox() {
  const { t, lang } = useLang();
  const list = useNotices();
  const label: Record<NoticeStatus, string> = {
    new: t("statusNew"), reconciled: t("statusReconciled"), drafted: t("statusDrafted"), filed: t("statusFiled"),
  };

  if (!list) return <PageSkeleton />;
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">{t("myNotices")}</h1>
      {list.length === 0 ? (
        <EmptyState title={t("emptyInbox")} text={t("emptyInboxSub")}>
          <LinkButton href="/">{t("trySample")}</LinkButton>
        </EmptyState>
      ) : (
        <>
        <Summary list={list} />
        <ul className="space-y-3">
          {[...list].sort((a, b) => dueKey(a).localeCompare(dueKey(b)) || b.createdAt - a.createdAt).map((n) => {
            const st = statusOf(n);
            return (
              <li key={n.id}>
                <Card className="flex flex-col gap-3 sm:flex-row sm:items-center">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link href={`/notice/${n.id}`} className="text-lg font-bold text-brand hover:underline">{n.notice.form ?? "Notice"}</Link>
                      <SeverityBadge severity={n.notice.severity} />
                      <Badge className={CLS[st]} data-testid="status">{label[st]}</Badge>
                      {!n.filed && (daysLeft(n.notice.reply_due_date) ?? 0) < 0 && <Badge className="bg-red-100 text-red-900" data-testid="overdue-badge">{t("overdueBadge")}</Badge>}
                    </div>
                    <p className="mt-1 text-sm text-muted">
                      {n.notice.tax_period?.label ?? ""} &middot; {t("replyBy")} {fmtDate(n.notice.reply_due_date, lang)}
                    </p>
                    <Followups n={n} />
                    <p className="mt-1">{n.filed ? <span className="text-sm text-muted">{t("filed")}</span> : <DaysLeft due={n.notice.reply_due_date} />}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <LinkButton href={`/notice/${n.id}`} variant="outline" size="sm">{t("open")}</LinkButton>
                    <Button variant="outline" size="sm" aria-pressed={!!n.filed} onClick={() => updateNotice(n.id, { filed: !n.filed })}>
                      {n.filed ? t("filed") : t("markFiled")}
                    </Button>
                    <Button variant="danger" size="sm" onClick={() => deleteNotice(n.id)} aria-label={`${t("del")} ${n.notice.form ?? ""}`}>
                      <Trash2 className="h-4 w-4" aria-hidden /> {t("del")}
                    </Button>
                  </div>
                </Card>
              </li>
            );
          })}
        </ul>
        </>
      )}
    </div>
  );
}
