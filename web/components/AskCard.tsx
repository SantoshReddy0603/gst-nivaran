"use client";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { ExternalLink, Loader2, Mic, Send, Square, Volume2 } from "lucide-react";
import { askNotice } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { canListen, hasVoice, listen, speak, speechSupported, stopSpeech, voicesReady } from "@/lib/speech";
import { localizeDates, modelLabel } from "@/lib/utils";
import type { Answer, NoticeExtraction, Reconciliation } from "@/lib/types";
import { Button, Card, SectionTitle } from "./ui";
import { AdaptionChip } from "./ModelChip";

// the suggested questions go to the server in English, which is also how the demo answers are stored
const SUGGESTED = [
  { key: "askQ1", q: "When must I reply?" },
  { key: "askQ2", q: "Do I have to pay now?" },
  { key: "askQ3", q: "What happens if I ignore it?" },
] as const;

const REAL_Q = { key: "askQReal", q: "Is this notice real?" } as const;

export function AskCard({ notice, sampleId, reconciliation, fake }: { notice: NoticeExtraction; sampleId?: string; reconciliation?: Reconciliation; fake?: boolean }) {
  const { t, lang } = useLang();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [ans, setAns] = useState<Answer | null>(null);

  const voiceIn = useSyncExternalStore(() => () => {}, canListen, () => false);
  const voiceOut = useSyncExternalStore(() => () => {}, speechSupported, () => false);
  const [listening, setListening] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [noVoice, setNoVoice] = useState(false);
  const stopListening = useRef<() => void>(undefined);

  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    void voicesReady(); // start loading the voices before the first answer
    return () => { alive.current = false; stopListening.current?.(); stopSpeech(); };
  }, []);

  const speechLang = (a: Answer) => `${a.lang ?? lang}-IN`;
  async function readOut(a: Answer) {
    await voicesReady();
    if (!alive.current) return;
    setNoVoice(!hasVoice(speechLang(a)));
    setPlaying(true);
    speak(localizeDates(a.answer, a.lang === "en" ? "en" : lang), speechLang(a), () => setPlaying(false));
  }
  function hush() {
    stopSpeech();
    setPlaying(false);
  }

  // a question asked by voice is sent at once, and its answer is read out
  function mic() {
    if (listening) {
      stopListening.current?.();
      return setListening(false);
    }
    hush();
    setErr("");
    setListening(true);
    stopListening.current = listen(`${lang}-IN`, (q) => {
      setListening(false);
      if (!q) return setErr(t("voiceFail"));
      setText(q.slice(0, 300));
      void send(q.slice(0, 300), true);
    });
  }

  async function send(q: string, aloud = false) {
    q = q.trim();
    if (!q || busy) return;
    hush();
    setBusy(true);
    setErr("");
    setNoVoice(false);
    try {
      const a = await askNotice(notice, q, lang, sampleId, reconciliation);
      setAns(a);
      if (aloud) void readOut(a);
    } catch (x) {
      setErr((x as Error).message || t("askFailed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card data-testid="ask-card">
      <SectionTitle id="ask-h">{t("askTitle")}</SectionTitle>
      <div className="-mt-2 mb-3"><AdaptionChip /></div>
      <div className="mb-3 flex flex-wrap gap-2">
        {SUGGESTED.map((s) => (s.key === "askQ2" && fake ? REAL_Q : s)).map((s) => (
          <button
            key={s.key} type="button" disabled={busy} onClick={() => { setText(""); send(s.q); }}
            className="min-h-9 cursor-pointer rounded-full border border-line px-3 text-sm text-brand hover:bg-brand-soft disabled:opacity-60"
          >
            {t(s.key)}
          </button>
        ))}
      </div>
      <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="flex gap-2">
        <input
          aria-labelledby="ask-h" value={text} maxLength={300} placeholder={t("askPlaceholder")}
          onChange={(e) => setText(e.target.value)} className="min-h-11 min-w-0 flex-1 rounded-lg border border-line px-3"
        />
        <Button type="submit" disabled={busy || !text.trim()}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Send className="h-4 w-4" aria-hidden />} {t("askButton")}
        </Button>
      </form>
      {voiceIn && (
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1">
          <Button type="button" size="sm" variant={listening ? "danger" : "outline"} aria-pressed={listening} disabled={busy} onClick={mic} data-testid="ask-voice">
            {listening ? <Square className="h-4 w-4" aria-hidden /> : <Mic className="h-4 w-4" aria-hidden />} {listening ? t("stop") : t("voiceAsk")}
          </Button>
          <p className="text-xs text-muted" role="status">{listening ? t("voiceListening") : t("voiceNote")}</p>
        </div>
      )}
      {busy && <p role="status" className="mt-3 text-sm text-muted">{t("askThinking")}</p>}
      {err && <p role="alert" className="mt-3 text-sm text-red-700">{err}</p>}
      {ans && !busy && (
        <div className="mt-4 rounded-lg border-l-4 border-brand bg-brand-soft p-3 text-sm" data-testid="ask-answer">
          <p className="leading-relaxed">{localizeDates(ans.answer, lang)}</p>
          {ans.citations.length > 0 && (
            <ul className="mt-2 flex flex-wrap gap-2" aria-label={t("sources")}>
              {ans.citations.map((c, i) => (
                <li key={i}>
                  <a href={c.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-full border border-line bg-white px-3 py-1 text-xs text-brand hover:underline">
                    {c.label} <ExternalLink className="h-3 w-3" aria-hidden />
                  </a>
                </li>
              ))}
            </ul>
          )}
          {voiceOut && (
            <Button type="button" size="sm" variant="outline" className="mt-2" aria-pressed={playing} onClick={() => (playing ? hush() : void readOut(ans))}>
              {playing ? <Square className="h-4 w-4" aria-hidden /> : <Volume2 className="h-4 w-4" aria-hidden />} {playing ? t("stop") : t("readAloud")}
            </Button>
          )}
          {noVoice && <p role="status" className="mt-2 text-xs text-muted">{t("noVoice")}</p>}
          {ans.lang === "en" && lang !== "en" && <p className="mt-2 text-xs text-muted" data-testid="ask-english">{t("askEnglishNote")}</p>}
          {ans.trace && ans.trace.length > 0 && (
            <div className="mt-2 text-xs text-muted" data-testid="ask-trace">
              <p className="font-semibold">{t("askTrace")}</p>
              <ul className="mt-1 space-y-1 font-mono">
                {ans.trace.map((s, i) => <li key={i} className="break-words">{s.line}</li>)}
              </ul>
            </div>
          )}
          {ans.offline && <p className="mt-2 text-xs text-muted" data-testid="ask-offline">{t("offlineNote")}</p>}
          <p className="mt-2 text-xs text-muted">{t("askModel").replace("{m}", ans.model === "rules" ? t("askRules") : modelLabel(ans.model))}</p>
        </div>
      )}
    </Card>
  );
}
