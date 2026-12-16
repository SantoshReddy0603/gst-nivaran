"use client";
import Link from "next/link";
import { useLang } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export function NoticeNav({ id, current, noRecon, noReply }: { id: string; current: "notice" | "reconcile" | "reply"; noRecon?: boolean; noReply?: boolean }) {
  const { t } = useLang();
  const all = [
    ["notice", `/notice/${id}`, t("how1t")],
    ["reconcile", `/notice/${id}/reconcile`, t("findMismatch")],
    ["reply", `/notice/${id}/reply`, t("draftReply")],
  ] as const;
  const items = all.filter(([k]) => (k !== "reconcile" || !noRecon) && (k !== "reply" || !noReply)).map(([k, h, l], i) => [k, h, `${i + 1}. ${l}`] as const);
  return (
    <nav aria-label="Steps" className="flex gap-1 rounded-xl border border-line bg-white p-1">
      {items.map(([k, href, label]) => (
        <Link
          key={k} href={href} aria-current={k === current ? "page" : undefined}
          className={cn("min-w-0 flex-1 rounded-lg px-1.5 py-2.5 text-center text-xs font-semibold wrap-break-word sm:px-3 sm:text-sm", k === current ? "bg-brand text-white" : "text-ink hover:bg-brand-soft")}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}
