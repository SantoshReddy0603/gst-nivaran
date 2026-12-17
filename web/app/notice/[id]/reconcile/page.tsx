"use client";
import { useState } from "react";
import { useParams } from "next/navigation";
import { Loader2 } from "lucide-react";
import { reconcileFiles, sampleReconcile } from "@/lib/api";
import { updateNotice, useNotice } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import { checkSize } from "@/lib/image";
import { FileField } from "@/components/FileField";
import { Button, Card, ErrorState, LinkButton, PageSkeleton, SectionTitle } from "@/components/ui";
import { NoticeNav } from "@/components/NoticeNav";
import { ReconResult } from "@/components/ReconResult";

export default function ReconcilePage() {
  const { id } = useParams<{ id: string }>();
  const { t } = useLang();
  const rec = useNotice(id);
  const [b2, setB2] = useState<File[]>([]);
  const [reg, setReg] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  if (rec === undefined) return <PageSkeleton />;
  if (rec === null) {
    return (
      <ErrorState title={t("errorTitle")} message={t("notFound")}>
        <LinkButton href="/">{t("goHome")}</LinkButton>
      </ErrorState>
    );
  }

  async function run(fn: () => Promise<import("@/lib/types").Reconciliation>) {
    setBusy(true);
    setErr("");
    try {
      updateNotice(id, { reconciliation: await fn() });
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const amount = rec.notice.amounts?.total ?? null;

  if (rec.hasRecon === false) {
    return (
      <div className="space-y-5">
        <NoticeNav id={id} current="reconcile" noRecon />
        <h1 className="text-2xl font-bold">{t("findMismatch")}</h1>
        <Card className="space-y-3">
          <p>{t("noReconNeeded")}</p>
          <LinkButton href={`/notice/${id}/reply`}>{t("draftReply")}</LinkButton>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <NoticeNav id={id} current="reconcile" />
      <h1 className="text-2xl font-bold">{t("findMismatch")}</h1>
      {rec.reconciliation ? (
        <>
          <ReconResult r={rec.reconciliation} id={id} followups={rec.followups} onReset={() => updateNotice(id, { reconciliation: undefined })} />
          <LinkButton href={`/notice/${id}/reply`} size="lg">{t("draftReply")}</LinkButton>
        </>
      ) : (
        <div className="space-y-4">
          <p className="max-w-2xl text-muted">
            {t("reconIntro")}
          </p>
          {rec.sampleId && (
            <Card className="flex flex-col gap-3 bg-brand-soft sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm font-medium text-brand-dark">{t("sampleHint")}</p>
              <Button variant="accent" disabled={busy} onClick={() => run(() => sampleReconcile(rec.sampleId!))}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : null} {t("useSample")}
              </Button>
            </Card>
          )}
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              if (reg && b2.length) void run(() => { checkSize([...b2, reg]); return reconcileFiles(b2, reg, amount); });
            }}
          >
            <Card className="space-y-4">
              <SectionTitle>{t("yourFiles")}</SectionTitle>
              <div>
                <label htmlFor="b2" className="mb-1 block text-sm font-semibold">{t("gstr2bLabel")}</label>
                <FileField id="b2" testId="gstr2b-input" multiple accept=".json,.xlsx,application/json" onFiles={setB2} />
              </div>
              <div>
                <label htmlFor="reg" className="mb-1 block text-sm font-semibold">{t("registerLabel")}</label>
                <FileField id="reg" testId="register-input" accept=".xlsx,.csv" onFiles={(f) => setReg(f[0] ?? null)} />
              </div>
              <p className="text-xs text-muted">{t("sizeHint")}</p>
              <Button type="submit" disabled={busy || !reg || !b2.length}>
                {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} {t("findMismatch")}
              </Button>
            </Card>
          </form>
          {busy && <p role="status" className="text-sm text-muted">{t("matching")}</p>}
          {err && <ErrorState message={err} onRetry={() => setErr("")} title={t("errorTitle")} retryLabel={t("retry")} />}
        </div>
      )}
    </div>
  );
}
