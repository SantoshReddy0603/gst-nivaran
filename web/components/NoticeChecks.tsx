"use client";
import { Fragment } from "react";
import { CheckCircle2, ShieldAlert, ShieldCheck, TriangleAlert } from "lucide-react";
import type { Authenticity, AuthCheck, TimeLimit } from "@/lib/types";
import { useLang } from "@/lib/i18n";
import { fmtDate } from "@/lib/utils";
import { Card, SectionTitle } from "./ui";

const LEVEL = {
  green: { box: "border-emerald-300 bg-emerald-50", text: "text-emerald-900", badge: "bg-emerald-100 text-emerald-900", icon: ShieldCheck },
  amber: { box: "border-amber-300 bg-amber-50", text: "text-amber-900", badge: "bg-amber-100 text-amber-900", icon: TriangleAlert },
  red: { box: "border-red-300 bg-red-50", text: "text-red-900", badge: "bg-red-100 text-red-900", icon: ShieldAlert },
} as const;

export function TimeLimitCard({ tl }: { tl: TimeLimit }) {
  const { t, lang } = useLang();
  const k = tl.status === "ok" ? LEVEL.green : tl.status === "barred" ? LEVEL.red : LEVEL.amber;
  const Icon = tl.status === "ok" ? CheckCircle2 : k.icon;
  const text = tl.status === "ok" && tl.order_deadline
    ? (tl.notice_deadline ? t("tlOkFull").replace("{n}", fmtDate(tl.notice_deadline, lang)) + " " : "") +
      t("tlOk").replace("{d}", fmtDate(tl.order_deadline, lang)) +
      (tl.order_extendable_to ? t("tlExtTo").replace("{e}", fmtDate(tl.order_extendable_to, lang)) : "") + "."
    : tl.status === "barred" ? t("tlBarred") : t("tlAskCa");
  return (
    <div data-testid="time-limit" data-status={tl.status} className={`flex items-start gap-3 rounded-xl border p-3 ${k.box}`}>
      <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${k.text}`} aria-hidden />
      <div className="min-w-0 text-sm">
        <p className={`font-semibold ${k.text}`}>{text}</p>
        <p className="text-muted">
          {tl.section ? `${t("tlSection").replace("{s}", tl.section)}${tl.fy ? `, FY ${tl.fy}` : ""}` : t("tlTitle")}
          {tl.extended ? ` ${t("tlExtended")}` : ""}
          {tl.citation && <>{" "}<a href={tl.citation.url} target="_blank" rel="noreferrer" className="font-medium text-brand underline">{tl.citation.label}</a></>}
        </p>
      </div>
    </div>
  );
}

// the evidence word is highlighted inside the line of the notice it came from
function Evidence({ ev }: { ev: AuthCheck["evidence"][number] }) {
  const i = ev.context.toLowerCase().indexOf(ev.word.toLowerCase());
  if (i < 0) return <q className="text-xs"><mark className="rounded bg-yellow-200 px-0.5">{ev.word}</mark></q>;
  return (
    <q className="text-xs text-muted">
      {ev.context.slice(0, i)}<mark className="rounded bg-yellow-200 px-0.5 text-ink">{ev.context.slice(i, i + ev.word.length)}</mark>{ev.context.slice(i + ev.word.length)}
    </q>
  );
}

export function AuthenticityCard({ a }: { a: Authenticity }) {
  const { t } = useLang();
  const k = LEVEL[a.level];
  const Icon = k.icon;
  const lead = { green: "authGreen", amber: "authAmber", red: "authRed" } as const;
  const word = { green: "authOk", amber: "authCheck", red: "authBad" } as const;
  const body = (
    <>
      <div className="flex items-start gap-3">
        <Icon className={`mt-0.5 h-6 w-6 shrink-0 ${k.text}`} aria-hidden />
        <div>
          <SectionTitle>{t("authTitle")}</SectionTitle>
          <p className={`-mt-2 text-sm font-semibold ${k.text}`}>{t(lead[a.level])}</p>
        </div>
      </div>
      <ul className="space-y-2">
        {a.checks.map((c) => (
          <li key={c.id} className="text-sm">
            <span className={`mr-2 inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${LEVEL[c.level].badge}`}>{t(word[c.level])}</span>
            <span className="font-medium">{t(`authc_${c.id}` as "authc_gstin_valid")}</span>
            {c.level !== "green" && c.evidence.length > 0 && (
              <span className="mt-1 block space-y-1">
                {c.evidence.map((ev, i) => <Fragment key={i}><Evidence ev={ev} /><br /></Fragment>)}
              </span>
            )}
          </li>
        ))}
      </ul>
      <p className="text-sm">
        {t("authPortal")}{" "}
        {a.verify_rfn_url && <a href={a.verify_rfn_url} target="_blank" rel="noreferrer" className="font-medium text-brand underline">{t("authVerifyRfn")}</a>}
      </p>
    </>
  );
  if (a.level === "green") {
    return (
      <details data-testid="authenticity" data-level="green" className={`rounded-xl border p-3 ${k.box}`}>
        <summary className={`flex cursor-pointer items-center gap-2 text-sm font-semibold ${k.text}`}>
          <Icon className="h-5 w-5 shrink-0" aria-hidden /> {t("authOneLine")}
          <span className="ml-auto font-medium text-brand underline">{t("authDetails")}</span>
        </summary>
        <div className="mt-3 space-y-3">{body}</div>
      </details>
    );
  }
  return <Card data-testid="authenticity" data-level={a.level} className={`space-y-3 border ${k.box}`}>{body}</Card>;
}
