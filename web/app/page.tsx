"use client";
import { useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Receipt, ScanLine, ShieldAlert } from "lucide-react";
import { useProfile } from "@/lib/profile";
import { useNotices } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import { inr, titleCase } from "@/lib/utils";
import { Card, EmptyState, LinkButton, PageSkeleton, SectionTitle } from "@/components/ui";
import { DaysLeft } from "@/components/NoticeHeader";
import { byDue, NoticeStats } from "@/components/NoticeStats";

const ACTIONS = [
  { href: "/read", icon: ScanLine, title: "navRead", sub: "uploadHint", go: "uploadNotice", main: true },
  { href: "/early", icon: ShieldAlert, title: "navEarly", sub: "dashEarly", go: "dashStart", main: false },
  { href: "/outward", icon: Receipt, title: "outwardOpen", sub: "outwardCard", go: "open", main: false },
] as const;

const SHOWN = 4;

export default function Dashboard() {
  const { t } = useLang();
  const router = useRouter();
  const profile = useProfile();
  const list = useNotices();
  useEffect(() => {
    if (profile === null) router.replace("/login");
  }, [profile, router]);

  if (!profile || !list) return <PageSkeleton />;
  const open = list.filter((n) => !n.filed).sort(byDue);
  const name = profile.name || t("loginGuestName");
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold wrap-break-word">{t("dashHello").replace("{n}", name)}</h1>
        <p className="mt-1 max-w-2xl text-muted">{t("tagline")}</p>
      </div>
      <NoticeStats list={list} />

      <section aria-labelledby="need-h">
        <SectionTitle id="need-h">{t("needsAttention")}</SectionTitle>
        {open.length === 0 ? (
          <EmptyState title={t("emptyInbox")} text={t("dashNone")}>
            <LinkButton href="/read" variant="accent">{t("navRead")}</LinkButton>
          </EmptyState>
        ) : (
          <Card className="p-0 sm:p-0">
            <ul className="divide-y divide-line" data-testid="attention">
              {open.slice(0, SHOWN).map((n) => (
                <li key={n.id}>
                  <Link href={`/notice/${n.id}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 hover:bg-brand-soft">
                    <span className="min-w-0 flex-1">
                      <span className="block font-semibold text-brand">{n.notice.form ?? "Notice"}</span>
                      <span className="block truncate text-sm text-muted">
                        {[n.notice.legal_name && titleCase(n.notice.legal_name), n.notice.tax_period?.label].filter(Boolean).join(" · ")}
                      </span>
                    </span>
                    <span className="text-right">
                      <span className="block font-semibold tabular-nums">{n.notice.amounts?.total != null ? inr(n.notice.amounts.total) : ""}</span>
                      <DaysLeft due={n.notice.reply_due_date} />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
            {list.length > SHOWN && <Link href="/inbox" className="block border-t border-line px-4 py-3 text-sm font-semibold text-brand hover:underline">{t("dashAll")}</Link>}
          </Card>
        )}
      </section>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {ACTIONS.map(({ href, icon: Icon, title, sub, go, main }) => (
          <Card key={href} className="flex flex-col items-start gap-2">
            <Icon className="h-6 w-6 text-brand" aria-hidden />
            <h2 className="text-lg font-semibold">{t(title)}</h2>
            <p className="flex-1 text-sm text-muted">{t(sub)}</p>
            <LinkButton href={href} variant={main ? "accent" : "outline"}>{t(go)}</LinkButton>
          </Card>
        ))}
      </div>
    </div>
  );
}
