"use client";
import { useEffect, useState, useSyncExternalStore } from "react";
import { ExternalLink, Square, Volume2 } from "lucide-react";
import type { Explanation as Ex } from "@/lib/types";
import { hasVoice, speak, speechSupported, stopSpeech } from "@/lib/speech";
import { useLang } from "@/lib/i18n";
import { Button, Card, SectionTitle } from "./ui";

export function ExplanationPanel({ e }: { e: Ex }) {
  const { t } = useLang();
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
        {noVoice && <p role="note" className="mb-2 rounded-lg bg-accent-soft p-2 text-xs text-accent">{t("noVoice")}</p>}
        <p className="text-lg font-semibold leading-snug">{e.headline}</p>
        <p className="mt-3 text-sm leading-relaxed text-ink/90">{e.what_it_means}</p>
        <div className="mt-4 rounded-lg border-l-4 border-accent bg-accent-soft p-3 text-sm">
          <p className="font-semibold">{t("ifIgnored")}</p>
          <p>{e.if_ignored}</p>
        </div>
        {e.deadline.rule && <p className="mt-3 text-sm text-muted">{e.deadline.rule}</p>}
      </Card>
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
      <Card>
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
      </Card>
    </div>
  );
}
