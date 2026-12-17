"use client";
import { useRef, useState } from "react";
import Link from "next/link";
import { Download, Loader2, Upload } from "lucide-react";
import { groupClients, loadDemoClients, type Client } from "@/lib/clients";
import { finishRead, readFile } from "@/lib/readNotice";
import { createNotice, statusOf, useNotices } from "@/lib/store";
import { toCsv } from "@/lib/csv";
import { useLang } from "@/lib/i18n";
import { download, inr, titleCase } from "@/lib/utils";
import { Button, Card, EmptyState, PageSkeleton } from "@/components/ui";
import { DaysLeft } from "@/components/NoticeHeader";
import { NoticeStats } from "@/components/NoticeStats";

const MAX_FILES = 5; // each file is a separate model call, and the API allows 20 calls in 10 minutes

const saveCsv = (list: Client[]) =>
  download("clients.csv", toCsv([
    ["client", "gstin", "notice", "period", "reply_by", "amount", "status"],
    ...list.flatMap((c) => c.notices.map((n) => [
      c.name, c.gstin, n.notice.form, n.notice.tax_period?.label, n.notice.reply_due_date, n.notice.amounts?.total, statusOf(n),
    ])),
  ]), "text/csv");

export default function ClientsPage() {
  const { t } = useLang();
  const notices = useNotices();
  const fileRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState("");
  const [errs, setErrs] = useState<string[]>([]);

  async function onFiles(all: File[]) {
    const files = all.slice(0, MAX_FILES);
    const bad = all.length > MAX_FILES ? [t("clientsMax").replace("{n}", String(MAX_FILES))] : [];
    setErrs(bad);
    for (const [i, f] of files.entries()) {
      setBusy(t("clientsBusy").replace("{a}", String(i + 1)).replace("{b}", String(files.length)));
      try {
        const got = await readFile(f);
        void finishRead(createNotice(got.notice), got);
      } catch (e) {
        bad.push(`${t("clientsFail").replace("{f}", f.name)}. ${(e as Error).message}`);
        setErrs([...bad]);
      }
    }
    setBusy("");
  }

  async function demo() {
    setErrs([]);
    setBusy(t("loading"));
    try {
      await loadDemoClients();
    } catch (e) {
      setErrs([(e as Error).message]);
    }
    setBusy("");
  }

  if (!notices) return <PageSkeleton />;
  const list = groupClients(notices);
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">{t("navClients")}</h1>
        <p className="mt-1 max-w-2xl text-muted">{t("clientsIntro")}</p>
      </div>

      <Card className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold">{t("clientsUpload")}</h2>
          <p className="text-sm text-muted">{t("clientsHint").replace("{n}", String(MAX_FILES))}</p>
        </div>
        <input
          ref={fileRef} type="file" multiple accept="application/pdf,image/jpeg,image/png" className="sr-only" data-testid="client-files"
          aria-label={t("clientsUpload")} tabIndex={-1}
          onChange={(e) => { const f = [...(e.target.files ?? [])]; e.target.value = ""; if (f.length) void onFiles(f); }}
        />
        <Button variant="accent" className="shrink-0" disabled={!!busy} onClick={() => fileRef.current?.click()}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Upload className="h-4 w-4" aria-hidden />} {t("chooseFile")}
        </Button>
      </Card>
      {busy && <p role="status" className="text-sm text-muted">{busy}</p>}
      {errs.length > 0 && <div role="alert" className="space-y-1 text-sm text-red-700">{errs.map((e) => <p key={e}>{e}</p>)}</div>}

      {list.length === 0 ? (
        <EmptyState title={t("clientsNone")} text={t("clientsNoneSub")}>
          <Button variant="outline" disabled={!!busy} onClick={demo} data-testid="demo-clients">{t("clientsSample")}</Button>
        </EmptyState>
      ) : (
        <>
          <NoticeStats list={notices} />
          <ul className="space-y-3" data-testid="clients">
            {list.map((c) => (
              <li key={c.key}>
                <Card className="p-0 sm:p-0">
                  <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 border-b border-line px-4 py-3">
                    <div className="min-w-0">
                      <h2 className="font-semibold">{c.name ? titleCase(c.name) : t("clientsNoName")}</h2>
                      <p className="text-sm text-muted">{c.gstin}</p>
                    </div>
                    {c.stake > 0 ? <p className="text-lg font-bold tabular-nums">{inr(c.stake)}</p>
                      : c.notices.some((n) => n.notice.model_pending) && <p role="status" className="text-sm text-muted">{t("aiChecking")}</p>}
                  </div>
                  <ul className="divide-y divide-line">
                    {c.notices.map((n) => (
                      <li key={n.id}>
                        <Link href={`/notice/${n.id}`} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2.5 hover:bg-brand-soft">
                          <span className="min-w-0"><b className="font-semibold text-brand">{n.notice.form ?? "Notice"}</b> <span className="text-sm text-muted">{n.notice.tax_period?.label}</span></span>
                          {n.filed ? <span className="text-sm text-muted">{t("filed")}</span> : <DaysLeft due={n.notice.reply_due_date} />}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </Card>
              </li>
            ))}
          </ul>
          <Button variant="outline" onClick={() => saveCsv(list)}><Download className="h-4 w-4" aria-hidden /> {t("downloadCsv")}</Button>
        </>
      )}
    </div>
  );
}
