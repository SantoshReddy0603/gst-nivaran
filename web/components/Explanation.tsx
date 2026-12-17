"use client";
import { useEffect, useState, useSyncExternalStore } from "react";
import { ExternalLink, Loader2, Square, Volume2 } from "lucide-react";
import type { Explanation as Ex } from "@/lib/types";
import { hasVoice, speak, speechSupported, stopSpeech } from "@/lib/speech";
import { tOr, useLang } from "@/lib/i18n";
import { localizeDates, modelLabel } from "@/lib/utils";
import { Button, Card, SectionTitle } from "./ui";
import { AdaptionChip, ModelChip } from "./ModelChip";

const RULE = { ruleASMT10: 1, ruleDRC01A: 1, ruleDRC01: 1, ruleREG17: 1, ruleDRC01B: 1, ruleDRC01C: 1, ruleDRC07: 1 };

// state of the "Run live" call on a sample: onRun is set for samples only
export interface LiveRun { onRun?: () => void; busy: boolean; info: { model: string; secs: string } | null; failed: boolean }

export function ExplanationPanel({ e: raw, form, fake, live, children }: { e: Ex; form: string | null; fake?: boolean; live?: LiveRun; children?: React.ReactNode }) {
  const { t, lang } = useLang();
  const L = (s: string) => localizeDates(s, lang);
  const e: Ex = fake ? {
    ...raw,
    headline: t("fakeHeadline"),
    what_it_means: t("fakeWhat"),
    if_ignored: t("fakeIgnored"),
    steps: [t("fakeStep1"), t("fakeStep2"), t("fakeStep3"), t("fakeStep4")],
    documents_needed: [],
    citations: [],
  } : {
    ...raw,
    headline: L(raw.headline),
    what_it_means: L(raw.what_it_means),
    if_ignored: L(raw.if_ignored),
    steps: raw.steps.map(L),
    documents_needed: raw.documents_needed.map(L),
  };
  const ruleKey = "rule" + (form ?? "").replace("-", "");
  const rule = !fake && raw.deadline.rule && tOr(t, lang, ruleKey in RULE ? ruleKey : "ruleDefault", L(raw.deadline.rule));
  const supported = useSyncExternalStore(() => () => {}, speechSupported, () => false);
  const [playing, setPlaying] = useState(false);
  const [noVoice, setNoVoice] = useState(false);

  useEffect(() => {
    // voices load lazily in some browsers
    if (speechSupported()) window.speechSynthesis.getVoices();
    return () => stopSpeech();
  }, []);

  function toggle() {
    if (playing) {
      stopSpeech();
      setPlaying(false);
      return;
    }
    const text = [e.headline, e.what_it_means, e.if_ignored, ...e.steps].join(". ");
    setNoVoice(!hasVoice(e.speech_lang));
    setPlaying(true);
    speak(text, e.speech_lang, () => setPlaying(false));
  }

  return (
    <div className="space-y-4">
      <Card>
        <div className="mb-2 flex flex-wrap items-start justify-between gap-2">
          <SectionTitle>{t("explanation")}</SectionTitle>
          {supported && (
            <Button size="sm" variant={playing ? "accent" : "outline"} onClick={toggle} aria-pressed={playing}>
              {playing ? <Square className="h-4 w-4" aria-hidden /> : <Volume2 className="h-4 w-4" aria-hidden />}
              {playing ? t("stop") : t("readAloud")}
            </Button>
          )}
        </div>
        {fake && <p role="alert" data-testid="fake-warning" className="mb-2 rounded-lg bg-red-50 p-2 text-sm font-semibold text-red-800">{t("authRed")}</p>}
        {noVoice && <p role="note" className="mb-2 rounded-lg bg-accent-soft p-2 text-xs text-accent">{t("noVoice")}</p>}
        <p className="text-lg font-semibold leading-snug">{e.headline}</p>
        <p className="mt-3 text-sm leading-relaxed text-ink/90">{e.what_it_means}</p>
        <div className="mt-4 rounded-lg border-l-4 border-accent bg-accent-soft p-3 text-sm">
          <p className="font-semibold">{t("ifIgnored")}</p>
          <p>{e.if_ignored}</p>
        </div>
        {rule && <p className="mt-3 text-sm text-muted">{rule}</p>}
        {!fake && raw.deadline.estimated && <p className="mt-1 text-xs text-muted" data-testid="dl-estimated">{t("dlEstimated")}</p>}
        {!fake && raw.deadline.from_issue && <p className="mt-1 text-xs text-muted" data-testid="dl-from-issue">{t("dlFromIssue")}</p>}
        {!fake && raw.offline && <p role="note" data-testid="offline-note" className="mt-2 text-xs text-muted">{t("offlineNote")}</p>}
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <ModelChip kind="explain" model={raw.model} />
          {raw.recorded && <span data-testid="chip-recorded" className="inline-flex items-center rounded-full border border-line bg-paper px-3 py-1 text-xs text-muted">{t("recordedAnswer")}</span>}
          <AdaptionChip />
          {!fake && live?.onRun && (
            <Button size="sm" variant="outline" data-testid="run-live" onClick={live.onRun} disabled={live.busy}>
              {live.busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} {t("runLive")}
            </Button>
          )}
        </div>
        {live?.busy && <p role="status" className="mt-2 text-xs text-muted">{t("liveRunning")}</p>}
        {live?.info && !live.busy && <p role="status" data-testid="live-info" className="mt-2 text-xs font-medium text-brand-dark">{t("liveAnswer").replace("{m}", modelLabel(live.info.model)).replace("{s}", live.info.secs)}</p>}
        {live?.failed && !live.busy && <p role="alert" data-testid="live-failed" className="mt-2 text-xs text-accent">{t("liveFailed")}</p>}
      </Card>
      {children}
      <Card>
        <SectionTitle>{t("steps")}</SectionTitle>
        <ol className="space-y-2">
          {e.steps.map((s, i) => (
            <li key={i} className="flex gap-3 text-sm">
              <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-brand text-xs font-bold text-white">{i + 1}</span>
              <span className="pt-0.5">{s}</span>
            </li>
          ))}
        </ol>
      </Card>
      {e.documents_needed.length > 0 && <Card>
        <SectionTitle>{t("documents")}</SectionTitle>
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {e.documents_needed.map((d, i) => <li key={i}>{d}</li>)}
        </ul>
        {e.citations.length > 0 && (
          <>
            <h3 className="mb-1 mt-4 text-sm font-semibold">{t("sources")}</h3>
            <ul className="flex flex-wrap gap-2">
              {e.citations.map((c, i) => (
                <li key={i}>
                  <a href={c.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-full border border-line px-3 py-1 text-sm text-brand underline-offset-2 hover:bg-brand-soft hover:underline">
                    {c.label} <ExternalLink className="h-3 w-3" aria-hidden />
                  </a>
                </li>
              ))}
            </ul>
          </>
        )}
      </Card>}
    </div>
  );
}
