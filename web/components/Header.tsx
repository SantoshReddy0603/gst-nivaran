"use client";
import Link from "next/link";
import { LANGS, useLang } from "@/lib/i18n";
import type { Lang } from "@/lib/types";

export function Header() {
  const { lang, setLang, t } = useLang();
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-5xl items-center gap-1 px-3 py-2.5 sm:gap-4 sm:px-4">
        <Link href="/" className="mr-auto flex items-center gap-2 font-bold text-brand" aria-label="GST Nivaran home">
          <span aria-hidden className="grid h-8 w-8 place-items-center rounded-lg bg-brand text-sm text-white">GN</span>
          <span className="hidden text-lg sm:inline">GST Nivaran</span>
        </Link>
        <nav className="flex items-center gap-1 text-sm font-medium" aria-label="Main">
          <Link href="/inbox" className="rounded-md px-1.5 py-2 hover:bg-brand-soft sm:px-3">{t("inbox")}</Link>
          <Link href="/adaption" className="rounded-md px-1.5 py-2 hover:bg-brand-soft sm:px-3">Adaption</Link>
          <Link
            href="/how-it-works"
            aria-label={t("howItWorks")}
            title={t("howItWorks")}
            className="rounded-md px-2 py-2 hover:bg-brand-soft sm:px-3"
          >
            <span className="hidden sm:inline">{t("howItWorks")}</span>
            <span
              aria-hidden
              className="grid h-6 w-6 place-items-center rounded-full border border-brand text-xs font-bold text-brand sm:hidden"
            >
              ?
            </span>
          </Link>
        </nav>
        <label className="sr-only" htmlFor="lang">{t("language")}</label>
        <select
          id="lang"
          value={lang}
          onChange={(e) => setLang(e.target.value as Lang)}
          className="min-h-10 rounded-lg border border-line bg-white px-2 text-sm"
        >
          {LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
      </div>
    </header>
  );
}
