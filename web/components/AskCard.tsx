"use client";
import { useState } from "react";
import { ExternalLink, Loader2, Send } from "lucide-react";
import { askNotice } from "@/lib/api";
import { useLang } from "@/lib/i18n";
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

  async function send(q: string) {
    q = q.trim();
    if (!q || busy) return;
    setBusy(true);
    setErr("");
    try {
      setAns(await askNotice(notice, q, lang, sampleId, reconciliation));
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
