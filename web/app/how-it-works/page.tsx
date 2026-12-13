"use client";
import { Fragment, useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import { getModel } from "@/lib/api";
import type { ModelInfo } from "@/lib/types";
import { useLang } from "@/lib/i18n";
import Link from "next/link";
import { CompareReaders } from "@/components/CompareReaders";
import { Badge, Card, ErrorState, SectionTitle, Skeleton } from "@/components/ui";

const STEPS = [
  ["hwS1t", "hwS1"],
  ["hwS2t", "hwS2"],
  ["hwS3t", "hwS3"],
  ["hwS4t", "hwS4"],
  ["hwS5t", "hwS5"],
] as const;

const RECON = [
  ["reconEngine", "97.9%", "4.6%"],
  ["reconBase", "80.5%", "22.8%"],
] as const;

const pct = (v: number) => (v <= 1 ? (v * 100).toFixed(1) : v.toFixed(1)) + "%";
const short = (id: string) => id.slice(0, 8);

export default function HowItWorks() {
  const { t } = useLang();
  const [m, setM] = useState<ModelInfo | null>(null);
  const [err, setErr] = useState("");
  const [tick, setTick] = useState(0);
  useEffect(() => {
    getModel().then(setM).catch((e: Error) => setErr(e.message));
  }, [tick]);
  const load = () => {
    setErr("");
    setTick((x) => x + 1);
  };

  const scored = m ? m.eval.some((r) => r.form_acc || r.field_acc) : false;
  const ft = m?.finetune;
  const ftRows = ft ? m?.datasets?.find((d) => d.id === ft.dataset_id)?.rows : undefined;

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-bold">{t("howItWorks")}</h1>

      <section aria-labelledby="pipe">
        <SectionTitle id="pipe">{t("hwPipeline")}</SectionTitle>
        <ol className="flex flex-col items-stretch gap-1 md:flex-row md:gap-2">
          {STEPS.map(([title, text], i) => (
            <Fragment key={title}>
              <li className={`flex-1 rounded-xl border p-4 ${i === 1 || i === 3 ? "border-brand bg-brand-soft" : "border-line bg-white"}`}>
                <p className="text-xs font-semibold text-muted">{t("hwStep")} {i + 1}</p>
                <p className="font-bold text-brand">{t(title)}</p>
                <p className="mt-1 text-sm text-muted">{t(text)}</p>
              </li>
              {i < STEPS.length - 1 && (
                <li aria-hidden className="grid place-items-center text-muted">
                  <ArrowRight className="h-5 w-5 rotate-90 md:rotate-0" />
                </li>
              )}
            </Fragment>
          ))}
        </ol>
      </section>

      <section aria-labelledby="recon">
        <SectionTitle id="recon">{t("reconTitle")}</SectionTitle>
        <Card className="space-y-3">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[460px] text-sm">
              <caption className="mb-2 text-left text-sm text-muted">{t("reconCaption")}</caption>
              <thead className="bg-paper text-xs uppercase text-muted">
                <tr><th className="px-3 py-2 text-left">{t("reconMethod")}</th><th className="px-3 py-2 text-right">{t("reconLines")}</th><th className="px-3 py-2 text-right">{t("reconItc")}</th></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {RECON.map(([k, acc, err]) => (
                  <tr key={k}>
                    <td className="px-3 py-2 font-medium">{t(k)}</td>
                    <td className="px-3 py-2 text-right">{acc}</td>
                    <td className="px-3 py-2 text-right">{err}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-sm text-muted">{t("reconMiss")}</p>
        </Card>
      </section>

      <section aria-labelledby="model">
        <SectionTitle id="model">{t("hwModelCard")}</SectionTitle>
        {err ? (
          <ErrorState message={err} onRetry={load} title={t("errorTitle")} retryLabel={t("retry")} />
        ) : !m ? (
          <Skeleton className="h-40" />
        ) : (
          <Card className="space-y-5">
            <dl className="grid gap-3 text-sm sm:grid-cols-3">
              <div><dt className="text-muted">{t("hwLive")}</dt><dd className="font-semibold break-words">{m.model}</dd></div>
              {m.base_model !== m.model && (
                <div><dt className="text-muted">{t("hwBaseModel")}</dt><dd className="font-semibold break-words">{m.base_model}</dd></div>
              )}
            </dl>
            {m.served && <p className="text-sm">{m.served}</p>}

            {scored && (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[460px] text-sm">
                  <caption className="mb-2 text-left text-sm text-muted">
                    {m.eval_set ? `Held-out set of ${m.eval_set.n} notices. ${m.eval_set.field_acc_note.charAt(0).toUpperCase()}${m.eval_set.field_acc_note.slice(1)}. Latency is ${m.eval_set.latency}.` : "Held-out notices"}
                  </caption>
                  <thead className="bg-paper text-xs uppercase text-muted">
                    <tr><th className="px-3 py-2 text-left">{t("hwModel")}</th><th className="px-3 py-2 text-right">{t("hwForm")}</th><th className="px-3 py-2 text-right">{t("hwField")}</th><th className="px-3 py-2 text-right">{t("hwLatency")}</th></tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {m.eval.map((r) => (
                      <tr key={r.name}>
                        <td className="px-3 py-2 font-medium">{r.name}</td>
                        <td className="px-3 py-2 text-right">{pct(r.form_acc)}</td>
                        <td className="px-3 py-2 text-right">{pct(r.field_acc)}</td>
                        <td className="px-3 py-2 text-right">{r.latency_ms.toLocaleString("en-IN")} ms</td>
                      </tr>
                    ))}
                    {m.app_eval && (
                      <tr data-testid="app-eval">
                        <td className="px-3 py-2 font-medium">{t("hwAppEval")}</td>
                        <td className="px-3 py-2 text-right">{pct(m.app_eval.form_acc)}</td>
                        <td className="px-3 py-2 text-right">{pct(m.app_eval.field_acc)}</td>
                        <td className="px-3 py-2 text-right">{m.app_eval.latency_ms.toLocaleString("en-IN")} ms</td>
                      </tr>
                    )}
                  </tbody>
                </table>
                {m.app_eval && <p className="mt-2 text-xs text-muted">{t("hwUsedRate").replace("{p}", pct(m.app_eval.model_used_rate).replace("%", ""))}</p>}
              </div>
            )}
          </Card>
        )}
      </section>

      <p>
        <Link href="/adaption" className="font-semibold text-brand underline">{t("adnLink")}</Link>
      </p>

      <section aria-labelledby="cmp">
        <SectionTitle id="cmp">{t("cmpTitle")}</SectionTitle>
        <CompareReaders />
      </section>

      {m && (m.pipeline || m.datasets || ft) && (
        <section aria-labelledby="adapt">
          <SectionTitle id="adapt">{t("hwAdaption")}</SectionTitle>
          <Card className="space-y-5">
            {m.pipeline && (
              <ol className="space-y-2">
                {m.pipeline.map((s, i) => (
                  <li key={i} className="flex gap-3 text-sm">
                    <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-brand text-xs font-bold text-white">{i + 1}</span>
                    <span className="pt-0.5">{s}</span>
                  </li>
                ))}
              </ol>
            )}
            {m.datasets && (
              <ul className="grid gap-3 sm:grid-cols-2">
                {m.datasets.map((d) => (
                  <li key={d.id} className="rounded-lg border border-line p-3 text-sm">
                    <p className="font-semibold">{d.rows.toLocaleString("en-IN")} rows</p>
                    <p className="text-muted">{d.role}</p>
                    <p className="mt-1 break-all font-mono text-xs text-muted">dataset {short(d.id)}</p>
                  </li>
                ))}
              </ul>
            )}
            {ft && (
              <div className="rounded-lg bg-brand-soft p-4 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="font-semibold text-brand-dark">{ft.tool}: {ft.base} ({ft.method}{ftRows ? `, ${ftRows.toLocaleString("en-IN")} ${t("hwRows").toLowerCase()}` : ""})</p>
                  <Badge className="bg-white text-brand-dark">{ft.served_live ? t("hwServed") : t("hwNotServed")}</Badge>
                </div>
                <p className="mt-2">Won <strong>{pct(ft.best_win_rate_vs_base)}</strong> of comparisons against its base model. Run <span className="font-mono text-xs">{short(ft.run_id)}</span>.</p>
                <p className="mt-1 text-muted">{ft.note}</p>
                {ft.local_eval && (
                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full min-w-[420px] bg-white text-left text-sm" data-testid="ft-eval">
                      <thead><tr className="text-xs uppercase text-muted"><th className="p-2">Model</th><th className="p-2 text-right">Form</th><th className="p-2 text-right">Fields</th><th className="p-2 text-right">Latency</th></tr></thead>
                      <tbody>
                        {ft.local_eval.map((r) => (
                          <tr key={r.name} className="border-t border-line">
                            <td className="p-2">{r.name}</td>
                            <td className="p-2 text-right">{r.form_acc == null ? "n/a" : pct(r.form_acc)}</td>
                            <td className="p-2 text-right">{pct(r.field_acc)}</td>
                            <td className="p-2 text-right">{r.latency_ms.toLocaleString("en-IN")} ms</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    {ft.local_eval_note && <p className="mt-2 text-xs text-muted">{ft.local_eval_note}</p>}
                  </div>
                )}
              </div>
            )}
          </Card>
        </section>
      )}

      <section aria-labelledby="checks">
        <SectionTitle id="checks">{t("hwChecksTitle")}</SectionTitle>
        <Card>
          <ul className="list-disc space-y-2 pl-5 text-sm">
            <li>{t("hwC1")}</li>
            <li>{t("hwC2")}</li>
            <li>{t("hwC3")}</li>
            <li>{t("hwC4")}</li>
          </ul>
        </Card>
      </section>

      <section aria-labelledby="priv">
        <SectionTitle id="priv">{t("hwPrivacy")}</SectionTitle>
        <Card>
          <ul className="list-disc space-y-2 pl-5 text-sm">
            <li>{t("privacy")} {t("hwP1")}</li>
            <li>{t("hwP2")}</li>
            <li>{t("hwP3")}</li>
            <li>{t("hwP4")}</li>
            <li>{t("hwP5")}</li>
            <li className="font-semibold">{t("disclaimer")}</li>
          </ul>
        </Card>
      </section>
    </div>
  );
}
