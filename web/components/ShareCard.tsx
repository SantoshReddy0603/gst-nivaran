"use client";
import { useState } from "react";
import { Check, Copy, MessageCircle, Send } from "lucide-react";
import type { StoredNotice } from "@/lib/types";
import { buildShare, shareUrl } from "@/lib/share";
import { useLang } from "@/lib/i18n";
import { fmtDate } from "@/lib/utils";
import { Button, Card } from "./ui";

export function ShareCard({ rec }: { rec: StoredNotice }) {
  const { t, lang } = useLang();
  const [copied, setCopied] = useState(false);
  const [err, setErr] = useState(false);

  async function link() {
    return shareUrl(buildShare(rec.notice, rec.reconciliation, rec.reply));
  }

  async function copy() {
    setErr(false);
    try {
      await navigator.clipboard.writeText(await link());
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setErr(true);
    }
  }

  async function whatsapp() {
    setErr(false);
    try {
      const msg = t("shareMsg").replace("{form}", rec.notice.form ?? "GST").replace("{date}", fmtDate(rec.notice.reply_due_date, lang));
      window.open(`https://wa.me/?text=${encodeURIComponent(`${msg}\n${await link()}`)}`, "_blank", "noopener");
    } catch {
      setErr(true);
    }
  }

  return (
    <Card className="space-y-3 bg-brand-soft">
      <h2 className="flex items-center gap-2 text-lg font-semibold"><Send className="h-5 w-5 text-brand" aria-hidden /> {t("shareTitle")}</h2>
      <p className="text-sm text-muted">{t("shareSub")}</p>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Button variant="accent" onClick={whatsapp} data-testid="share-wa">
          <MessageCircle className="h-4 w-4" aria-hidden /> {t("shareWhatsapp")}
        </Button>
        <Button variant="outline" onClick={copy} data-testid="share-copy">
          {copied ? <Check className="h-4 w-4" aria-hidden /> : <Copy className="h-4 w-4" aria-hidden />} {copied ? t("copied") : t("shareCopy")}
        </Button>
      </div>
      {err && <p role="alert" className="text-sm text-red-700">{t("shareFail")}</p>}
    </Card>
  );
}
