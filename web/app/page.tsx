"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Camera, Check, FileText, Search, ShieldCheck, Upload, Loader2, Languages } from "lucide-react";
import { explain, extractFile, extractFileModel, extractPages, extractSample, extractTextModel, getSamples } from "@/lib/api";
import { checkSize, prepareUpload } from "@/lib/image";
import { createNotice, getMyGstin, updateNotice } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import type { NoticeExtraction, Sample } from "@/lib/types";
import { Badge, Button, Card, ErrorState, LinkButton, Skeleton } from "@/components/ui";

// how many of the notice's details are filled in
const filled = (n: NoticeExtraction) =>
  [n.form, n.gstin, n.legal_name, n.reference_no, n.issue_date, n.reply_due_date, n.tax_period, n.reply_form, n.amounts]
    .filter(Boolean).length + (n.sections.length ? 1 : 0) + (n.discrepancies.length ? 1 : 0);

// Runs after the page has moved on: swaps the model's result into the saved notice, or keeps the rules result.
function upgrade(id: string, rules: NoticeExtraction, file: File) {
  extractFileModel(file, getMyGstin()).then((m) => {
    if (!m) return updateNotice(id, { notice: { ...rules, model_pending: false }, ai: { state: "failed", added: 0 } });
    const added = Math.max(0, filled(m) - filled(rules));
    // new details change what the explanation says, so it is fetched again
    updateNotice(id, { notice: { ...m, model_pending: false }, ai: { state: "done", added }, ...(added ? { explanations: {} } : {}) });
  });
}

const SCAN_STEP = 2; // pages the API reads in one call
const SCAN_MAX = 8;
const morePages = (n: NoticeExtraction) => n.pages_total != null && n.pages_read != null && Math.min(n.pages_total, SCAN_MAX) > SCAN_STEP;

// A long scan: the notice opens from its first two pages, the rest are read here and then used together.
async function readRest(id: string, first: NoticeExtraction, file: File) {
  const last = Math.min(first.pages_total ?? 0, SCAN_MAX);
  let text = first.raw_text ?? "";
  let read = first.pages_read ?? 0;
  for (let start = SCAN_STEP + 1; start <= last; start += SCAN_STEP) {
    const more = await extractPages(file, start);
    if (!more) break;
    text += `\n\n${more.text}`;
    read += more.pages_read;
    updateNotice(id, { notice: { ...first, pages_read: read, model_pending: true } });
  }
  const all = read > (first.pages_read ?? 0) ? await extractTextModel(text, getMyGstin()) : null;
  if (!all) return updateNotice(id, { notice: { ...first, model_pending: false }, ai: { state: "failed", added: 0 } });
  const added = Math.max(0, filled(all) - filled(first));
  updateNotice(id, {
    notice: { ...all, pages_read: read, pages_total: first.pages_total, model_pending: false },
    ai: { state: "done", added }, explanations: {},
  });
}

export default function Home() {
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
  const upFile = useRef<File>(undefined);

  const [tick, setTick] = useState(0);
  useEffect(() => {
    getSamples().then(setSamples).catch((e: Error) => setLoadErr(e.message));
  }, [tick]);
  const load = () => {
    setLoadErr("");
    setTick((x) => x + 1);
  };

  function finish(n: NoticeExtraction, sampleId?: string, hasRecon?: boolean, hasOutward?: boolean) {
    router.push(`/notice/${createNotice(n, sampleId, hasRecon, hasOutward)}`);
  }

  async function run(key: string, fn: () => Promise<NoticeExtraction>, sampleId?: string, hasRecon?: boolean, withSteps?: boolean, hasOutward?: boolean) {
    setBusy(key);
    setStep(0);
    setErr("");
    try {
      const got = await fn();
      const long = withSteps && !!upFile.current && morePages(got);
      const n = long ? { ...got, model_pending: true } : got;
      if (!withSteps) return finish(n, sampleId, hasRecon, hasOutward);
      // uploads take a few seconds: explain here so the second step is real
      setStep(1);
      const e = await explain(n, lang, sampleId).catch(() => null);
      const id = createNotice(n, sampleId, hasRecon, hasOutward);
      if (e) updateNotice(id, { explanations: { [lang]: e } });
      if (long && upFile.current) readRest(id, n, upFile.current);
      else if (n.model_pending && upFile.current) upgrade(id, n, upFile.current);
      router.push(`/notice/${id}`);
    } catch (e) {
      setErr((e as Error).message);
      setBusy(null);
    }
  }

  const openSample = (s: Sample) => run(s.id, () => extractSample(s.id), s.id, s.has_reconciliation, false, s.has_outward);
  const heroSample = samples?.find((s) => s.id === "asmt10-itc");

  const onFile = (f: File | undefined) => {
    if (!f) return;
    setPhoto(f.type.startsWith("image/"));
    run("upload", async () => {
      upFile.current = await prepareUpload(f);
      checkSize([upFile.current]);
      return extractFile(upFile.current, getMyGstin());
    }, undefined, undefined, true);
  };

  return (
    <div className="space-y-10">
      <section className="rounded-2xl bg-brand px-5 py-8 text-white sm:px-10 sm:py-12 lg:grid lg:grid-cols-[1fr_340px] lg:items-center lg:gap-10">
        <div>
        <h1 className="max-w-2xl text-3xl font-bold leading-tight wrap-break-word sm:text-4xl">{t("tagline")}</h1>
        <p className="mt-4 max-w-2xl text-base text-white/85 sm:text-lg">{t("heroSub")}</p>
        <div className="mt-6 flex flex-col gap-3 sm:flex-row">
          <Button
            size="lg" variant="accent"
            onClick={() => document.getElementById("samples")?.scrollIntoView({ behavior: "smooth" })}
          >
            <FileText className="h-5 w-5" aria-hidden /> {t("trySample")}
          </Button>
          <Button size="lg" variant="outline" onClick={() => fileRef.current?.click()} disabled={!!busy}>
            <Upload className="h-5 w-5" aria-hidden /> {t("uploadNotice")}
          </Button>
        </div>
        <p className="mt-4 flex items-start gap-2 text-sm text-white/80">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /> {t("privacy")}
        </p>
        <p className="mt-2 text-sm text-white/80" data-testid="impact">{t("impactStat")}</p>
        </div>
        <button
          type="button" data-testid="hero-preview" aria-label={`${t("previewTitle")}: ${t("previewCta")}`}
          disabled={!!busy || !heroSample} onClick={() => heroSample && openSample(heroSample)}
          className="hidden cursor-pointer rounded-xl bg-white p-5 text-left text-ink shadow-lg transition hover:shadow-xl focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-60 lg:block"
        >
          <span className="block text-xs font-semibold uppercase text-muted">{t("previewTitle")}</span>
          <span className="mt-2 block text-2xl font-bold">Rs 66,006</span>
          <span className="block text-sm text-muted">{t("previewOf")}</span>
          <span className="mt-4 block space-y-2 text-sm">
            {(["previewS1", "previewS2", "previewS3"] as const).map((k, i) => (
              <span key={k} className="flex items-center gap-2">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand text-xs font-bold text-white">{i + 1}</span>{t(k)}
              </span>
            ))}
          </span>
          <span className="mt-4 inline-flex min-h-10 items-center rounded-lg bg-accent px-4 text-sm font-semibold text-white">{t("previewCta")}</span>
        </button>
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

      <section aria-labelledby="up-h">
        <Card className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 id="up-h" className="text-lg font-semibold">{t("uploadNotice")}</h2>
            <p className="text-sm text-muted">{t("uploadHint")} {t("sizeHint")}</p>
          </div>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button variant="outline" onClick={() => fileRef.current?.click()} disabled={!!busy}>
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

      <section aria-labelledby="out-h">
        <Card className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 id="out-h" className="text-base font-semibold">{t("outwardTitle")}</h2>
            <p className="text-sm text-muted">{t("outwardCard")}</p>
          </div>
          <LinkButton href="/outward" variant="outline">{t("outwardOpen")}</LinkButton>
        </Card>
      </section>

      <section aria-labelledby="how-h">
        <h2 id="how-h" className="sr-only">{t("howItWorks")}</h2>
        <ol className="grid gap-3 sm:grid-cols-3">
          {[
            [Languages, t("how1t"), t("how1")],
            [Search, t("how2t"), t("how2")],
            [FileText, t("how3t"), t("how3")],
          ].map(([Icon, title, text], i) => {
            const I = Icon as typeof Search;
            return (
              <li key={i} className="flex gap-3 rounded-xl border border-line bg-white p-4">
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-brand-soft text-brand">
                  <I className="h-5 w-5" aria-hidden />
                </span>
                <div>
                  <p className="font-semibold">{i + 1}. {title as string}</p>
                  <p className="text-sm text-muted">{text as string}</p>
                </div>
              </li>
            );
          })}
        </ol>
      </section>
    </div>
  );
}
