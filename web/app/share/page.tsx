"use client";
import { useEffect, useState } from "react";
import { Copy, Check, ShieldCheck } from "lucide-react";
import { decodeShare, type SharePayload } from "@/lib/share";
import { STATUS, STATUS_ORDER } from "@/lib/status";
import { useLang } from "@/lib/i18n";
import { daysLeft, fmtDate, inr } from "@/lib/utils";
import { Badge, Button, Card, ErrorState, LinkButton, PageSkeleton, SectionTitle } from "@/components/ui";
import { DaysLeft } from "@/components/NoticeHeader";
import { SeverityBadge } from "@/components/SeverityBadge";

export default function SharePage() {
  const { t, lang } = useLang();
  const [p, setP] = useState<SharePayload | null | undefined>(undefined);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const d = new URLSearchParams(window.location.hash.slice(1)).get("d");
    (d ? decodeShare(d) : Promise.resolve(null)).then(setP);
  }, []);

  if (p === undefined) return <PageSkeleton />;
  if (p === null) {
    return (
      <ErrorState title={t("errorTitle")} message={t("shareBad")}>
        <LinkButton href="/">{t("goHome")}</LinkButton>
      </ErrorState>
    );
  }

  const n = p.notice;
  const r = p.recon;
  const d = daysLeft(n.due);

  return (
    <div className="space-y-5">
      <p className="flex items-start gap-2 rounded-lg bg-brand-soft p-3 text-sm font-medium text-brand-dark">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /> {t("shareReadOnly")}
      </p>
      <h1 className="text-2xl font-bold">{t("shareView")}</h1>

      <Card className="space-y-4" data-testid="share-notice">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-2xl font-bold text-brand">{n.form ?? "Notice"}</span>
          <SeverityBadge severity={n.severity} />
        </div>
        {n.title && <p className="text-sm text-muted">{n.title}</p>}
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("replyBy")} {fmtDate(n.due, lang)}</p>
            <div className={`mt-1 rounded-lg p-3 ${d !== null && d < 7 ? "bg-red-50" : "bg-brand-soft"}`}><DaysLeft due={n.due} big /></div>
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("amountInNotice")}</p>
            <p className="mt-1 rounded-lg bg-paper p-3 text-3xl font-bold sm:text-4xl">{inr(n.total)}</p>
          </div>
        </div>
        <dl className="grid gap-2 text-sm sm:grid-cols-2">
          {([
            ["GSTIN", n.gstin], [t("taxpayer"), n.name], [t("refNo"), n.ref], [t("taxPeriod"), n.period], [t("issuedOn"), n.issued ? fmtDate(n.issued, lang) : null],
          ] as const).map(([k, v]) => v && (
            <div key={k}><dt className="text-muted">{k}</dt><dd className="font-medium break-words">{v}</dd></div>
          ))}
        </dl>
      </Card>

      {r && (
        <section aria-labelledby="ms-h" className="space-y-3">
          <SectionTitle id="ms-h">{t("mismatchSummary")}</SectionTitle>
          <Card>
            <p className="font-semibold" data-testid="share-explains">{t("explainsOf").replace("{a}", inr(r.explained ?? 0)).replace("{b}", inr(r.noticeAmount ?? r.excess))}</p>
            <p className="mt-1 text-sm text-muted">{t("excessItc")}: {inr(r.excess)} &middot; {r.books} {t("inBooks")}, {r.gstr2b} {t("inGstr2b")}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {STATUS_ORDER.filter((k) => r.counts[k]).map((k) => (
                <Badge key={k} className={STATUS[k].cls}>{STATUS[k].label}: {r.counts[k]}</Badge>
              ))}
            </div>
          </Card>
        </section>
      )}

      {p.rows && p.rows.length > 0 && (
        <section aria-labelledby="fl-h">
          <SectionTitle id="fl-h">{t("flaggedInvoices")} ({p.rows.length})</SectionTitle>
          <div className="overflow-x-auto rounded-xl border border-line bg-white">
            <table className="w-full text-sm">
              <thead className="bg-paper text-xs uppercase text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 text-left">Status</th><th scope="col" className="px-3 py-2 text-left">{t("supplier")}</th>
                  <th scope="col" className="px-3 py-2 text-left">{t("invoice")}</th><th scope="col" className="px-3 py-2 text-right">ITC</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line" data-testid="share-rows">
                {p.rows.map(([s, name, gstin, inv, date, risk], i) => (
                  <tr key={inv + i}>
                    <td className="px-3 py-2"><Badge className={STATUS[s]?.cls}>{STATUS[s]?.label ?? s}</Badge></td>
                    <td className="px-3 py-2"><p className="font-medium">{name}</p><p className="text-xs text-muted">{gstin}</p></td>
                    <td className="whitespace-nowrap px-3 py-2">{inv}<p className="text-xs text-muted">{fmtDate(date, lang)}</p></td>
                    <td className={`whitespace-nowrap px-3 py-2 text-right font-semibold ${risk ? "text-red-700" : ""}`}>{inr(risk)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {p.draft && (
        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">{t("draftReply")} ({p.draft.form})</h2>
          <p className="font-medium">{p.draft.subject}</p>
          <pre data-testid="share-draft" className="whitespace-pre-wrap rounded-lg bg-paper p-3 font-sans text-sm leading-relaxed">{p.draft.body}</pre>
          {p.draft.annexures.length > 0 && <p className="text-sm text-muted">{p.draft.annexures.join("; ")}</p>}
          <p className="text-sm font-medium text-accent">{p.draft.disclaimer}</p>
          <Button
            variant="outline"
            onClick={async () => {
              try { await navigator.clipboard.writeText(p.draft!.body); } catch {}
              setCopied(true);
              setTimeout(() => setCopied(false), 1800);
            }}
          >
            {copied ? <Check className="h-4 w-4" aria-hidden /> : <Copy className="h-4 w-4" aria-hidden />} {copied ? t("copied") : t("copyDraft")}
          </Button>
        </Card>
      )}
    </div>
  );
}
