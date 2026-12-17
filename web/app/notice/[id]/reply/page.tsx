"use client";
import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Download, Loader2, Package } from "lucide-react";
import { draftReply, replyPdf } from "@/lib/api";
import { rememberGstin, updateNotice, useNotice } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import { buildCaPack } from "@/lib/capack";
import { download, inr } from "@/lib/utils";
import type { ReplyDraft, StoredNotice, Taxpayer } from "@/lib/types";
import { Button, Card, ErrorState, LinkButton, PageSkeleton, SectionTitle } from "@/components/ui";
import { NoticeNav } from "@/components/NoticeNav";
import { ShareCard } from "@/components/ShareCard";

function ReplyView({ rec }: { rec: StoredNotice }) {
  const { lang, t } = useLang();
  const id = rec.id;
  const [tp, setTp] = useState<Taxpayer>(
    rec.taxpayer ?? { name: rec.notice.legal_name ?? "", gstin: rec.notice.gstin ?? "", address: "", signatory: "" },
  );
  const [confirmations, setConfirmations] = useState<string[]>([]);
  const fake = rec.notice.authenticity?.level === "red";
  const toConfirm = [
    ...(fake ? [["verified_on_portal", "authConfirm", "confirmWhyPortal"]] as const : []),
    ...(rec.reconciliation ? [["goods_received", "confirmGoods", "confirmWhyGoods"], ["suppliers_written", "confirmSuppliers", "confirmWhySuppliers"]] as const : []),
    ...(rec.notice.form === "REG-17" ? [["default_unintentional", "confirmUnintentional", "confirmWhyUnintentional"]] as const : []),
  ];
  const tick = (k: string) => setConfirmations((c) => (c.includes(k) ? c.filter((x) => x !== k) : [...c, k]));
  const [draft, setDraft] = useState<ReplyDraft | null>(rec.reply ?? null);
  const [busy, setBusy] = useState(false);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [packBusy, setPackBusy] = useState(false);
  const [err, setErr] = useState("");

  async function make(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      rememberGstin(tp.gstin);
      const d = await draftReply(rec.notice, rec.reconciliation ?? null, tp, lang, confirmations, rec.sampleId);
      setDraft(d);
      updateNotice(id, { reply: d, taxpayer: tp });
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function pdf() {
    if (!draft) return;
    if (!tp.signatory.trim() || !tp.address.trim()) {
      setErr(t("pdfNeedFields"));
      return;
    }
    setPdfBusy(true);
    setErr("");
    try {
      const blob = await replyPdf(draft, rec.reconciliation ?? null, rec.sampleId);
      download(`reply-${draft.form}.pdf`, blob);
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setPdfBusy(false);
    }
  }

  async function pack() {
    if (!draft) return;
    setPackBusy(true);
    setErr("");
    try {
      const { name, blob } = await buildCaPack(rec, draft);
      download(name, blob);
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setPackBusy(false);
    }
  }

  const field = (k: keyof Taxpayer, label: string, ph = "") => (
    <div>
      <label htmlFor={"tp-" + k} className="mb-1 block text-sm font-semibold">{label}</label>
      <input
        id={"tp-" + k} value={tp[k]} placeholder={ph} onChange={(e) => setTp({ ...tp, [k]: e.target.value })}
        className="min-h-11 w-full rounded-lg border border-line px-3"
      />
    </div>
  );

  return (
    <div className="space-y-5">
      <NoticeNav id={id} current="reply" noRecon={rec.hasRecon === false} />
      <h1 className="text-2xl font-bold">{t("draftReply")}{rec.notice.reply_form ? ` (${rec.notice.reply_form})` : ""}</h1>
      <div role="note" className="rounded-lg border-l-4 border-accent bg-accent-soft p-3 text-sm font-medium">
        {t("draftNote")}
      </div>
      {!rec.reconciliation && rec.hasRecon !== false && (
        <p className="text-sm text-muted">
          {t("noFactsYet")} <Link className="font-semibold text-brand underline" href={`/notice/${id}/reconcile`}>{t("findMismatchFirst")}</Link>
        </p>
      )}
      <form onSubmit={make}>
        <Card className="space-y-4">
          <SectionTitle>{t("whoReplying")}</SectionTitle>
          <div className="grid gap-4 sm:grid-cols-2">
            {field("name", t("taxpayerName"))}
            {field("gstin", "GSTIN")}
            {field("signatory", t("signatory"), t("signatoryHint"))}
            {field("address", t("address"))}
          </div>
          {toConfirm.length > 0 && (
            <fieldset data-testid="confirmations">
              <legend className="text-sm font-semibold">{t("confirmTitle")}</legend>
              <p className="mt-1 text-sm text-muted">{t("confirmHint")}</p>
              {toConfirm.map(([k, label, why]) => (
                <label key={k} className="mt-2 flex items-start gap-2 text-sm">
                  <input type="checkbox" data-testid={`confirm-${k}`} className="mt-1 h-4 w-4" checked={confirmations.includes(k)} onChange={() => tick(k)} />
                  <span>{t(label)}<span className="block text-xs text-muted">{t(why)}</span></span>
                </label>
              ))}
            </fieldset>
          )}
          {fake && !confirmations.includes("verified_on_portal") && (
            <p role="alert" data-testid="auth-blocked" className="rounded-lg bg-red-50 p-3 text-sm font-medium text-red-900">{t("authBlocked")}</p>
          )}
          <Button type="submit" disabled={busy || (fake && !confirmations.includes("verified_on_portal"))}>
            {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} {draft ? t("draftAgain") : t("createDraft")}
          </Button>
        </Card>
      </form>
      {err && <ErrorState message={err} onRetry={() => setErr("")} title={t("errorTitle")} retryLabel={t("retry")} />}
      {busy && !draft && <p role="status" className="text-sm text-muted">{t("drafting")}</p>}
      {draft && (
        <Card className="space-y-3">
          <p data-testid="reply-says" className="rounded-lg bg-brand-soft p-3 text-sm text-brand-dark">
            <span className="font-semibold">{t("replySaysTitle")} </span>
            {(rec.reconciliation ? t("replySaysRecon") : t("replySaysPlain"))
              .replace("{form}", rec.notice.form ?? "")
              .replace("{a}", inr(rec.reconciliation?.summary.explained_amount ?? 0))
              .replace("{b}", inr(rec.reconciliation?.summary.notice_amount ?? rec.notice.amounts?.total ?? 0))}
          </p>
          <h2 className="text-lg font-semibold">{draft.subject}</h2>
          <label htmlFor="body" className="sr-only">{t("replyText")}</label>
          <textarea
            id="body" data-testid="reply-body" value={draft.body} rows={16}
            onChange={(e) => {
              const d = { ...draft, body: e.target.value };
              setDraft(d);
              updateNotice(id, { reply: d });
            }}
            className="w-full rounded-lg border border-line p-3 text-sm leading-relaxed"
          />
          {draft.annexures.length > 0 && <p className="text-sm text-muted">{t("attached")}: {draft.annexures.join("; ")}</p>}
          {draft.offline && <p className="text-xs text-muted" data-testid="draft-offline">{t("offlineNote")}</p>}
          <p className="text-sm font-medium text-accent">{draft.disclaimer}</p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button onClick={pdf} disabled={pdfBusy}>
              {pdfBusy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Download className="h-4 w-4" aria-hidden />} {t("downloadPdf")}
            </Button>
            <Button variant="outline" onClick={pack} disabled={packBusy} data-testid="ca-pack">
              {packBusy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Package className="h-4 w-4" aria-hidden />} {t("caPack")}
            </Button>
            <LinkButton href="/inbox" variant="outline">{t("myNotices")}</LinkButton>
          </div>
        </Card>
      )}
      {draft && <ShareCard rec={rec} />}
    </div>
  );
}

export default function ReplyPage() {
  const { id } = useParams<{ id: string }>();
  const { t } = useLang();
  const rec = useNotice(id);
  if (rec === undefined) return <PageSkeleton />;
  if (rec === null) {
    return (
      <ErrorState title={t("errorTitle")} message={t("notFound")}>
        <LinkButton href="/">{t("goHome")}</LinkButton>
      </ErrorState>
    );
  }
  return <ReplyView rec={rec} />;
}
