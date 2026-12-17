"use client";
import { Mail, MessageCircle } from "lucide-react";
import { useLang } from "@/lib/i18n";

// Opens WhatsApp or the mail app with the message filled in; the user picks the contact and sends it.
export function SendLinks({ msg, onSent }: { msg: string; onSent?: () => void }) {
  const { t } = useLang();
  return (
    <>
      <a
        href={`https://wa.me/?text=${encodeURIComponent(msg)}`} target="_blank" rel="noreferrer" onClick={onSent}
        className="inline-flex min-h-9 items-center gap-2 rounded-lg bg-[#1a7f4b] px-3 text-sm font-semibold text-white hover:bg-[#146339]"
      >
        <MessageCircle className="h-4 w-4" aria-hidden /> {t("sendWhatsapp")}
      </a>
      <a
        href={`mailto:?subject=${encodeURIComponent("GSTR-1 correction needed")}&body=${encodeURIComponent(msg)}`} onClick={onSent}
        className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-line bg-white px-3 text-sm font-semibold text-brand hover:bg-brand-soft"
      >
        <Mail className="h-4 w-4" aria-hidden /> {t("sendEmail")}
      </a>
    </>
  );
}
