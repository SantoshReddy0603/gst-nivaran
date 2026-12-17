"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Camera, Check, ShieldCheck, Upload, Loader2 } from "lucide-react";
import { explain, extractSample, getSamples } from "@/lib/api";
import { finishRead, readFile } from "@/lib/readNotice";
import { createNotice, updateNotice } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import type { Sample } from "@/lib/types";
import { Badge, Button, Card, ErrorState, Skeleton } from "@/components/ui";

export default function ReadPage() {
  const { t, lang } = useLang();
  const router = useRouter();
  const [samples, setSamples] = useState<Sample[] | null>(null);
  const [loadErr, setLoadErr] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const [step, setStep] = useState(0);
  const [photo, setPhoto] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const camRef = useRef<HTMLInputElement>(null);

  const [tick, setTick] = useState(0);
  useEffect(() => {
    getSamples().then(setSamples).catch((e: Error) => setLoadErr(e.message));
  }, [tick]);
  const load = () => {
    setLoadErr("");
    setTick((x) => x + 1);
  };

  async function run(key: string, fn: () => Promise<string>) {
    setBusy(key);
    setStep(0);
    setErr("");
    try {
      router.push(`/notice/${await fn()}`);
    } catch (e) {
      setErr((e as Error).message);
      setBusy(null);
    }
  }

  const openSample = (s: Sample) =>
    run(s.id, async () => createNotice(await extractSample(s.id), s.id, s.has_reconciliation, s.has_outward));

  const onFile = (f: File | undefined) => {
    if (!f) return;
    setPhoto(f.type.startsWith("image/"));
    run("upload", async () => {
      const got = await readFile(f);
      // uploads take a few seconds: explain here so the second step is real
      setStep(1);
      const e = await explain(got.notice, lang).catch(() => null);
      const id = createNotice(got.notice);
      if (e) updateNotice(id, { explanations: { [lang]: e } });
      void finishRead(id, got);
      return id;
    });
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">{t("navRead")}</h1>
        <p className="mt-1 max-w-2xl text-muted">{t("heroSub")}</p>
      </div>

      <section aria-labelledby="up-h">
        <Card className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 id="up-h" className="text-lg font-semibold">{t("uploadNotice")}</h2>
            <p className="text-sm text-muted">{t("uploadHint")} {t("sizeHint")}</p>
          </div>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button variant="accent" onClick={() => fileRef.current?.click()} disabled={!!busy}>
              <Upload className="h-4 w-4" aria-hidden /> {t("chooseFile")}
            </Button>
            <Button variant="outline" onClick={() => camRef.current?.click()} disabled={!!busy}>
              <Camera className="h-4 w-4" aria-hidden /> {t("takePhoto")}
            </Button>
          </div>
          <input
            ref={fileRef} type="file" hidden data-testid="notice-file"
            accept="image/*,application/pdf" onChange={(e) => onFile(e.target.files?.[0])} aria-label={t("chooseFile")}
          />
          <input
            ref={camRef} type="file" hidden accept="image/*" capture="environment"
            onChange={(e) => onFile(e.target.files?.[0])} aria-label={t("takePhoto")}
          />
        </Card>
      </section>

      {busy && (
        <div role="status" className="space-y-2 rounded-lg bg-brand-soft p-3 text-sm font-medium text-brand-dark">
          {busy === "upload" ? (
            [photo ? t("stepReadingPhoto") : t("stepReading"), t("stepExplaining")].map((label, i) => (
              <p key={i} className={`flex items-center gap-2 ${i > step ? "opacity-50" : ""}`}>
                {i < step ? <Check className="h-4 w-4" aria-hidden /> : i === step ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <span className="h-4 w-4" />}
                {i + 1}. {label}{i === step ? "..." : ""}
              </p>
            ))
          ) : (
            <p className="flex items-center gap-2"><Loader2 className="h-4 w-4 animate-spin" aria-hidden /> {t("reading")}...</p>
          )}
          {busy === "upload" && <p className="font-normal">{t("readingHint")}</p>}
        </div>
      )}
      {err && <ErrorState message={err} onRetry={() => setErr("")} />}

      <section id="samples" aria-labelledby="samples-h" className="scroll-mt-20">
        <h2 id="samples-h" className="text-xl font-semibold">{t("trySample")}</h2>
        <p className="mb-4 text-sm text-muted">{t("trySampleSub")}</p>
        {loadErr ? (
          <ErrorState message={loadErr} onRetry={load} title={t("errorTitle")} retryLabel={t("retry")} />
        ) : !samples ? (
          <div className="grid gap-3 sm:grid-cols-3">
            {[0, 1, 2].map((i) => <Skeleton key={i} className="h-32" />)}
          </div>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {samples.map((s) => (
              <li key={s.id}>
                <button
                  onClick={() => openSample(s)}
                  disabled={!!busy}
                  data-testid={`sample-${s.id}`}
                  className="flex h-full w-full cursor-pointer flex-col items-start gap-2 rounded-xl border border-line bg-white p-4 text-left shadow-sm transition hover:border-brand hover:shadow-md disabled:opacity-60"
                >
                  {s.id === "fake-notice" ? (
                    <Badge className="bg-red-100 text-red-900">{t("sample")}</Badge>
                  ) : s.id === "asmt10-itc" ? (
                    <Badge className="bg-brand text-white">{t("startHere")}</Badge>
                  ) : (
                    <Badge className="bg-accent-soft text-accent">{t("sample")}</Badge>
                  )}
                  <span className={`text-lg font-bold ${s.id === "fake-notice" ? "text-red-800" : "text-brand"}`}>{s.id === "fake-notice" ? t("fakeTag") : s.form}</span>
                  <span className="text-sm text-muted">{s.title.replace(/^[^:]+:\s*/, "")}</span>
                  {busy === s.id && <Loader2 className="h-4 w-4 animate-spin text-brand" aria-label="Loading" />}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <p className="flex items-start gap-2 text-sm text-muted">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /> {t("privacy")}
      </p>
    </div>
  );
}
