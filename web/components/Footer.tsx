"use client";
import { useLang } from "@/lib/i18n";

export function Footer() {
  const { t } = useLang();
  return (
    <footer className="mt-12 border-t border-line bg-white">
      <div className="mx-auto max-w-5xl px-4 py-6 text-sm text-muted">
        <p>{t("disclaimer")}</p>
        <p className="mt-1">{t("privacy")}</p>
      </div>
    </footer>
  );
}
