"use client";
import { LANGS, useLang } from "@/lib/i18n";
import type { Lang } from "@/lib/types";

export function LangSelect() {
  const { lang, setLang, t } = useLang();
  return (
    <>
      <label className="sr-only" htmlFor="lang">{t("language")}</label>
      <select
        id="lang" value={lang} onChange={(e) => setLang(e.target.value as Lang)}
        className="min-h-10 rounded-lg border border-line bg-white px-2 text-sm text-ink"
      >
        {LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
      </select>
    </>
  );
}
