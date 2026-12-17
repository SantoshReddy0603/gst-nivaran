"use client";
import Link from "next/link";
import { Trash2 } from "lucide-react";
import { deleteNotice, statusOf, updateNotice, useNotices } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import { daysLeft, fmtDate } from "@/lib/utils";
import type { NoticeStatus, StoredNotice } from "@/lib/types";
import { Badge, Button, Card, EmptyState, LinkButton, PageSkeleton } from "@/components/ui";
import { DaysLeft } from "@/components/NoticeHeader";
import { byDue, NoticeStats } from "@/components/NoticeStats";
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
          <LinkButton href="/read">{t("trySample")}</LinkButton>
        </EmptyState>
      ) : (
        <>
        <NoticeStats list={list} />
        <ul className="space-y-3">
          {[...list].sort(byDue).map((n) => {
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
