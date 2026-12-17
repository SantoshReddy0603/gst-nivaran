"use client";
import Link from "next/link";
import { useNotices } from "@/lib/store";
import { useLang, type TKey } from "@/lib/i18n";
import { titleCase } from "@/lib/utils";
import { Card, EmptyState, LinkButton, PageSkeleton } from "./ui";
import { DaysLeft } from "./NoticeHeader";
import { byDue } from "./NoticeStats";

// The menu's "Match invoices" and "Draft a reply": choose the open notice to work on.
export function PickNotice({ title, intro, step }: { title: TKey; intro: TKey; step: "reconcile" | "reply" }) {
  const { t } = useLang();
  const all = useNotices();
  if (!all) return <PageSkeleton />;
  // a step that a notice does not have is left out, as in the notice's own steps
  const list = all
    .filter((n) => !n.filed && (step === "reconcile" ? n.hasRecon !== false : n.notice.form !== "DRC-07" && n.notice.authenticity?.level !== "red"))
    .sort(byDue);
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">{t(title)}</h1>
        <p className="mt-1 max-w-2xl text-muted">{t(intro)}</p>
      </div>
      {list.length === 0 ? (
        <EmptyState title={t("emptyInbox")} text={t("pickNone")}>
          <LinkButton href="/read" variant="accent">{t("navRead")}</LinkButton>
        </EmptyState>
      ) : (
        <ul className="space-y-3" data-testid="pick">
          {list.map((n) => (
            <li key={n.id}>
              <Link href={`/notice/${n.id}/${step}`} className="block rounded-xl">
                <Card className="flex flex-wrap items-center justify-between gap-2 hover:border-brand">
                  <span className="min-w-0">
                    <span className="block font-semibold text-brand">{n.notice.form ?? "Notice"}</span>
                    <span className="block text-sm text-muted">
                      {[n.notice.legal_name && titleCase(n.notice.legal_name), n.notice.tax_period?.label].filter(Boolean).join(" · ")}
                    </span>
                  </span>
                  <DaysLeft due={n.notice.reply_due_date} />
                </Card>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {step === "reconcile" && (
        <p className="text-sm text-muted">{t("pickEarly")} <Link href="/early" className="font-semibold text-brand underline">{t("navEarly")}</Link></p>
      )}
    </div>
  );
}
