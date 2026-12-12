"use client";
import { useState } from "react";
import { useParams } from "next/navigation";
import { Download, Loader2 } from "lucide-react";
import { draftReply, replyPdf } from "@/lib/api";
import { updateNotice, useNotice } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import { download } from "@/lib/utils";
import type { ReplyDraft, StoredNotice, Taxpayer } from "@/lib/types";
import { Button, Card, ErrorState, LinkButton, PageSkeleton, SectionTitle } from "@/components/ui";
import { NoticeNav } from "@/components/NoticeNav";

function ReplyView({ rec }: { rec: StoredNotice }) {
  const { lang, t } = useLang();
  const id = rec.id;
  const [tp, setTp] = useState<Taxpayer>(
    rec.taxpayer ?? { name: rec.notice.legal_name ?? "", gstin: rec.notice.gstin ?? "", address: "", signatory: "" },
  );
  const [draft, setDraft] = useState<ReplyDraft | null>(rec.reply ?? null);
  const [busy, setBusy] = useState(false);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [err, setErr] = useState("");

  async function make(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      const d = await draftReply(rec.notice, rec.reconciliation ?? null, tp, lang);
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
    setPdfBusy(true);
    setErr("");
    try {
      const blob = await replyPdf(draft, rec.reconciliation ?? null);
      download(`reply-${draft.form}.pdf`, blob);
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setPdfBusy(false);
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
        Draft for review with your CA before filing.
      </div>
      {!rec.reconciliation && rec.hasRecon !== false && (
        <p className="text-sm text-muted">
          This draft has no invoice-wise facts yet. <a className="font-semibold text-brand underline" href={`/notice/${id}/reconcile`}>Find the mismatch first</a> for a stronger reply.
        </p>
      )}
      <form onSubmit={make}>
        <Card className="space-y-4">
          <SectionTitle>Who is replying</SectionTitle>
          <div className="grid gap-4 sm:grid-cols-2">
            {field("name", "Taxpayer name")}
            {field("gstin", "GSTIN")}
            {field("signatory", "Authorised signatory", "Name and designation")}
            {field("address", "Address")}
          </div>
          <Button type="submit" disabled={busy}>
            {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} {draft ? "Draft again" : "Create draft"}
          </Button>
        </Card>
      </form>
      {err && <ErrorState message={err} onRetry={() => setErr("")} title={t("errorTitle")} retryLabel={t("retry")} />}
      {busy && !draft && <p role="status" className="text-sm text-muted">Drafting your reply...</p>}
      {draft && (
        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">{draft.subject}</h2>
          <label htmlFor="body" className="sr-only">Reply text</label>
          <textarea
            id="body" data-testid="reply-body" value={draft.body} rows={16}
            onChange={(e) => {
              const d = { ...draft, body: e.target.value };
              setDraft(d);
              updateNotice(id, { reply: d });
            }}
            className="w-full rounded-lg border border-line p-3 text-sm leading-relaxed"
          />
          {draft.annexures.length > 0 && <p className="text-sm text-muted">Attached: {draft.annexures.join("; ")}</p>}
          <p className="text-sm font-medium text-accent">{draft.disclaimer}</p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button onClick={pdf} disabled={pdfBusy}>
              {pdfBusy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Download className="h-4 w-4" aria-hidden />} Download PDF
            </Button>
            <LinkButton href="/inbox" variant="outline">{t("myNotices")}</LinkButton>
          </div>
        </Card>
      )}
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
