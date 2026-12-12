"use client";
import { useState } from "react";
import { useParams } from "next/navigation";
import { Loader2 } from "lucide-react";
import { reconcileFiles, sampleReconcile } from "@/lib/api";
import { updateNotice, useNotice } from "@/lib/store";
import { useLang } from "@/lib/i18n";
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
          <p>This notice type does not need an invoice-wise mismatch check. You can go straight to the reply.</p>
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
          <ReconResult r={rec.reconciliation} onReset={() => updateNotice(id, { reconciliation: undefined })} />
          <LinkButton href={`/notice/${id}/reply`} size="lg">{t("draftReply")}</LinkButton>
        </>
      ) : (
        <div className="space-y-4">
          <p className="max-w-2xl text-muted">
            Upload the GSTR-2B you downloaded from the GST portal and your purchase register. We match them invoice by invoice on your phone or laptop and show what explains the notice.
          </p>
          {rec.sampleId && (
            <Card className="flex flex-col gap-3 bg-brand-soft sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm font-medium text-brand-dark">Trying a sample? Use the ready-made GSTR-2B and purchase register.</p>
              <Button variant="accent" disabled={busy} onClick={() => run(() => sampleReconcile(rec.sampleId!))}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : null} Use sample files
              </Button>
            </Card>
          )}
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              if (reg && b2.length) void run(() => reconcileFiles(b2, reg, amount));
            }}
          >
            <Card className="space-y-4">
              <SectionTitle>Your files</SectionTitle>
              <div>
                <label htmlFor="b2" className="mb-1 block text-sm font-semibold">GSTR-2B (.json or .xlsx, one or more months)</label>
                <input id="b2" data-testid="gstr2b-input" type="file" multiple accept=".json,.xlsx,application/json" onChange={(e) => setB2(Array.from(e.target.files ?? []))} className="block w-full rounded-lg border border-line p-2 text-sm" />
              </div>
              <div>
                <label htmlFor="reg" className="mb-1 block text-sm font-semibold">Purchase register (.xlsx or .csv)</label>
                <input id="reg" data-testid="register-input" type="file" accept=".xlsx,.csv" onChange={(e) => setReg(e.target.files?.[0] ?? null)} className="block w-full rounded-lg border border-line p-2 text-sm" />
              </div>
              <Button type="submit" disabled={busy || !reg || !b2.length}>
                {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} Find the mismatch
              </Button>
            </Card>
          </form>
          {busy && <p role="status" className="text-sm text-muted">Matching invoices...</p>}
          {err && <ErrorState message={err} onRetry={() => setErr("")} title={t("errorTitle")} retryLabel={t("retry")} />}
        </div>
      )}
    </div>
  );
}
