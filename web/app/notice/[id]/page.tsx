"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { explain } from "@/lib/api";
import { getNotice, updateNotice, useNotice } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import type { Lang, NoticeExtraction } from "@/lib/types";
import { Card, ErrorState, LinkButton, PageSkeleton, Skeleton } from "@/components/ui";
import { NoticeHeader } from "@/components/NoticeHeader";
import { FieldsTable } from "@/components/FieldsTable";
import { ExplanationPanel, type LiveRun } from "@/components/Explanation";
import { AskCard } from "@/components/AskCard";
import { NoticeNav } from "@/components/NoticeNav";
import { AuthenticityCard, TimeLimitCard } from "@/components/NoticeChecks";

export default function NoticePage() {
  const { id } = useParams<{ id: string }>();
  const { lang, t } = useLang();
  const rec = useNotice(id);
  const [err, setErr] = useState<{ lang: Lang; msg: string } | null>(null);
  const [tick, setTick] = useState(0);
  const [liveBusy, setLiveBusy] = useState(false);
  const [liveInfo, setLiveInfo] = useState<{ lang: Lang; model: string; secs: string } | null>(null);
  const [liveFail, setLiveFail] = useState<Lang | null>(null);

  const notice = rec?.notice;
  const sampleId = rec?.sampleId;
  const ex = rec?.explanations[lang];

  useEffect(() => {
    if (!notice || ex) return;
    let live = true;
    explain(notice, lang, sampleId)
      .then((e) => {
        if (live) updateNotice(id, { explanations: { ...getNotice(id)?.explanations, [lang]: e } });
      })
      .catch((e: Error) => {
        if (live) setErr({ lang, msg: e.message });
      });
    return () => {
      live = false;
    };
  }, [notice, ex, lang, sampleId, id, tick]);

  // asks the model for a fresh answer to a sample; the recorded text stays if the model does not answer
  async function runLive() {
    if (!notice) return;
    setLiveBusy(true);
    setLiveFail(null);
    const t0 = performance.now();
    try {
      const e = await explain(notice, lang, sampleId, true);
      if (!e.model || e.model === "rules") throw new Error("not live");
      updateNotice(id, { explanations: { ...getNotice(id)?.explanations, [lang]: { ...e, recorded: false } } });
      setLiveInfo({ lang, model: e.model, secs: ((performance.now() - t0) / 1000).toFixed(1) });
    } catch {
      setLiveFail(lang);
    } finally {
      setLiveBusy(false);
    }
  }

  const retry = () => {
    setErr(null);
    setTick((x) => x + 1);
  };

  if (rec === undefined) return <PageSkeleton />;
  if (rec === null) {
    return (
      <ErrorState title={t("errorTitle")} message={t("notFound")}>
        <LinkButton href="/">{t("goHome")}</LinkButton>
      </ErrorState>
    );
  }

  // edited details change the explanation inputs, so cached explanations are dropped
  const save = (n: NoticeExtraction) => updateNotice(id, { notice: n, explanations: {} });
  const failed = err && err.lang === lang ? err.msg : "";
  const fake = rec.notice.authenticity?.level === "red";
  const live: LiveRun = {
    onRun: sampleId ? runLive : undefined,
    busy: liveBusy,
    info: liveInfo && liveInfo.lang === lang ? liveInfo : null,
    failed: liveFail === lang,
  };
  const n = rec.notice;

  return (
    <div className="space-y-5">
      <NoticeHeader n={rec.notice} />
      {(rec.notice.model_pending || rec.ai) && (
        <p role="status" data-testid="ai-note" className="rounded-lg bg-brand-soft px-3 py-2 text-sm font-medium text-brand-dark">
          {rec.notice.model_pending && n.pages_total != null && n.pages_read != null
            ? t("pagesReading").replace("{a}", String(n.pages_read)).replace("{b}", String(Math.min(n.pages_total, 8)))
            : rec.notice.model_pending ? t("aiChecking")
            : rec.ai?.state === "failed" ? t("aiFailed")
            : rec.ai?.added ? `${t("aiAdded")} ${rec.ai.added}` : t("aiNone")}
        </p>
      )}
      {rec.notice.authenticity && <AuthenticityCard a={rec.notice.authenticity} />}
      {rec.notice.time_limit && !fake && <TimeLimitCard tl={rec.notice.time_limit} />}
      <NoticeNav id={id} current="notice" noRecon={rec.hasRecon === false} noReply={fake} />
      <div className="grid gap-5 lg:grid-cols-[1fr_1fr]">
        <div className="min-w-0 space-y-4 lg:order-2">
          {failed && !ex ? (
            <ErrorState message={failed} onRetry={retry} title={t("errorTitle")} retryLabel={t("retry")} />
          ) : !ex ? (
            <Card role="status" aria-label="Loading explanation" className="space-y-3">
              <Skeleton className="h-6 w-3/4" /><Skeleton /><Skeleton /><Skeleton className="w-2/3" /><Skeleton className="h-24" />
            </Card>
          ) : (
            <ExplanationPanel key={ex.lang + ex.headline} e={ex} form={rec.notice.form} fake={fake} live={live} />
          )}
        </div>
        <div className="min-w-0 space-y-4 lg:order-1">
          {!n.model_pending && n.pages_total != null && n.pages_read != null && n.pages_read < n.pages_total && (
            <p role="note" data-testid="pages-warn" className="rounded-lg border-l-4 border-accent bg-accent-soft p-3 text-sm font-medium">
              {t("pagesWarn").replace("{a}", String(n.pages_read)).replace("{b}", String(n.pages_total))}
            </p>
          )}
          <FieldsTable key={JSON.stringify(rec.notice)} n={rec.notice} onSave={save} estimateHref={rec.hasRecon !== false && !fake ? `/notice/${id}/reconcile` : undefined} />
          <AskCard notice={rec.notice} sampleId={sampleId} reconciliation={rec.reconciliation} fake={fake} />
          <div className="flex flex-col gap-3">
            {rec.hasOutward && <LinkButton href="/outward?sample=1" size="lg">{t("checkOutward")}</LinkButton>}
            {rec.hasRecon !== false && <LinkButton href={`/notice/${id}/reconcile`} size="lg">{t("findMismatch")}</LinkButton>}
            {fake ? (
              <a data-testid="fake-check-portal" href={rec.notice.authenticity?.verify_rfn_url ?? "https://services.gst.gov.in"} target="_blank" rel="noreferrer" className="inline-flex min-h-12 items-center justify-center rounded-xl bg-red-700 px-6 text-base font-semibold text-white hover:bg-red-800">
                {t("fakeNoPay")}
              </a>
            ) : (
              <LinkButton href={`/notice/${id}/reply`} size="lg" variant={rec.hasRecon === false && !rec.hasOutward ? "primary" : "outline"}>{t("draftReply")}</LinkButton>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
