"use client";
import { useEffect, useState } from "react";
import { getModel } from "@/lib/api";
import type { ModelInfo } from "@/lib/types";
import { LANGS, useLang, type TKey } from "@/lib/i18n";
import { Badge, Card, ErrorState, SectionTitle, Skeleton } from "@/components/ui";

const short = (id: string) => id.slice(0, 8);
const shortIds = (s: string) => s.replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g, short);
const pct = (v: number) => (v <= 1 ? (v * 100).toFixed(1) : v.toFixed(1)) + "%";
const LANG_LABEL = Object.fromEntries(LANGS.map((l) => [l.code, l.label]));

// Everything here comes from model_card.json through /api/model
export default function AdaptionPage() {
  const { t } = useLang();
  const [m, setM] = useState<ModelInfo | null>(null);
  const [err, setErr] = useState("");
  const [tick, setTick] = useState(0);
  useEffect(() => {
    getModel().then(setM).catch((e: Error) => setErr(e.message));
  }, [tick]);

  if (err) return <ErrorState message={err} onRetry={() => { setErr(""); setTick((x) => x + 1); }} title={t("errorTitle")} retryLabel={t("retry")} />;
  if (!m) return <Skeleton className="h-64" />;
  const stack = m.adaption.stack;
  const lg = m.languages;
  const ft = m.finetune;
  const ae = m.app_eval;
  const base2b = ft?.local_eval?.find((x) => x.name.endsWith("base"));
  const lora2b = ft?.local_eval?.find((x) => x.name.includes("LoRA"));
  const hosted = m.eval?.find((x) => x.name.startsWith("gemma-4-31b"));

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold">{t("adnTitle")}</h1>
        <p className="mt-1 text-sm text-muted">{t("adnSub")}</p>
      </div>

      {(ae?.field_acc_before_shots != null || base2b) && (
        <section aria-labelledby="adn-ba" data-testid="before-after">
          <SectionTitle id="adn-ba">{t("adnBeforeAfter")}</SectionTitle>
          <div className="grid gap-3 sm:grid-cols-2">
            {ae?.field_acc_before_shots != null && (
              <Card className="space-y-1 text-sm">
                <p className="font-semibold">{t("adnBaShots")}</p>
                <p className="text-3xl font-bold text-brand">{ae.field_acc_before_shots.toFixed(3)} <span className="text-muted">&rarr;</span> {ae.field_acc.toFixed(3)}</p>
                <p className="text-muted">{t("adnBaShotsNote").replace("{n}", String(ae.n))}</p>
              </Card>
            )}
            {base2b && lora2b && (
              <Card className="space-y-1 text-sm">
                <p className="font-semibold">{t("adnBaLora")}</p>
                <p className="text-3xl font-bold text-brand">{base2b.field_acc.toFixed(3)} <span className="text-muted">&rarr;</span> {lora2b.field_acc.toFixed(3)}</p>
                <p className="text-muted">{t("adnBaLoraNote").replace("{h}", hosted ? hosted.field_acc.toFixed(3) : "-")}</p>
              </Card>
            )}
          </div>
        </section>
      )}

      {stack && (
        <section aria-labelledby="adn-stack">
          <SectionTitle id="adn-stack">{t("adnStack")}</SectionTitle>
          <Card className="space-y-2 text-sm">
            <p className="break-all font-mono text-xs" data-testid="stack-id">{stack.id}</p>
            <p>{stack.model_id} · {stack.base}</p>
            <div className="flex flex-wrap gap-2">
              <Badge className="bg-brand-soft text-brand-dark">{t("adnNoTools")}</Badge>
              <Badge className="bg-brand-soft text-brand-dark">{t("adnNoMemory")}</Badge>
            </div>
            <p className="text-muted">{t("adnMemWhy")}</p>
          </Card>
        </section>
      )}

      <section aria-labelledby="adn-ds">
        <SectionTitle id="adn-ds">{t("adnDatasets")}</SectionTitle>
        <div className="overflow-x-auto rounded-xl border border-line bg-white">
          <table className="w-full min-w-[560px] text-left text-sm">
            <thead className="bg-paper text-xs uppercase text-muted">
              <tr><th className="px-3 py-2">{t("adnId")}</th><th className="px-3 py-2 text-right">{t("adnRows")}</th><th className="px-3 py-2">{t("adnPurpose")}</th></tr>
            </thead>
            <tbody className="divide-y divide-line">
              {(m.datasets ?? []).map((d) => (
                <tr key={d.id}>
                  <td className="px-3 py-2 font-mono text-xs" title={d.id}>{short(d.id)}</td>
                  <td className="px-3 py-2 text-right">{d.rows.toLocaleString("en-IN")}</td>
                  <td className="px-3 py-2">{d.role}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {m.runs && (
        <section aria-labelledby="adn-runs">
          <SectionTitle id="adn-runs">{t("adnRuns")}</SectionTitle>
          <div className="overflow-x-auto rounded-xl border border-line bg-white">
            <table className="w-full min-w-[560px] text-left text-sm">
              <thead className="bg-paper text-xs uppercase text-muted">
                <tr><th className="px-3 py-2">{t("adnRun")}</th><th className="px-3 py-2">{t("adnId")}</th><th className="px-3 py-2">{t("adnOn")}</th></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {m.runs.map((r) => (
                  <tr key={r.id + r.kind}>
                    <td className="px-3 py-2"><span className="font-medium">{r.kind}</span><br /><span className="text-xs text-muted">{r.note}</span></td>
                    <td className="px-3 py-2 font-mono text-xs" title={r.id}>{short(r.id)}</td>
                    <td className="px-3 py-2 font-mono text-xs" title={r.dataset_id}>{short(r.dataset_id)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {lg && (
        <section aria-labelledby="adn-judge">
          <SectionTitle id="adn-judge">{t("adnJudge")}</SectionTitle>
          <Card className="space-y-3">
            <p className="text-sm">{t("adnJudgeNote").replace("{n}", String(lg.judge.scale))}</p>
            <details className="text-sm">
              <summary className="cursor-pointer font-medium">{t("adnRubric")}</summary>
              <p className="mt-2 text-muted">{lg.judge.rubric}</p>
            </details>
            <p className="text-sm" data-testid="judge-all">
              {t("adnJudgeAll")} <strong>{lg.judge.all.score_translated_rows.toFixed(1)} / {lg.judge.scale}</strong> ({lg.judge.all.scored_rows} {t("adnRowsScored")}) ·{" "}
              <span className="font-mono text-xs" title={lg.judge.all.custom_eval_id}>{short(lg.judge.all.custom_eval_id)}</span>
            </p>
            {lg.judge.per_language.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[420px] text-left text-sm" data-testid="judge-scores">
                  <thead className="bg-paper text-xs uppercase text-muted">
                    <tr><th className="px-3 py-2">{t("language")}</th><th className="px-3 py-2 text-right">{t("adnScore")}</th><th className="px-3 py-2 text-right">{t("adnRows")}</th><th className="px-3 py-2">{t("adnId")}</th></tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {lg.judge.per_language.map((r) => (
                      <tr key={r.lang}>
                        <td className="px-3 py-2 font-medium">{LANG_LABEL[r.lang] ?? r.lang}</td>
                        <td className="px-3 py-2 text-right">{r.score.toFixed(1)} / {lg.judge.scale}</td>
                        <td className="px-3 py-2 text-right">{r.scored_rows}</td>
                        <td className="px-3 py-2 font-mono text-xs" title={r.custom_eval_id}>{short(r.custom_eval_id)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="text-sm text-muted" data-testid="judge-note">{t("adnJudgePending")}</p>
          </Card>
        </section>
      )}

      {m.ask_eval && (
        <section aria-labelledby="adn-ask">
          <SectionTitle id="adn-ask">{t("adnAsk")}</SectionTitle>
          <Card className="space-y-2 text-sm">
            <p>{t("adnAskNote")}</p>
            <p className="font-semibold" data-testid="ask-eval">
              {t("adnAskScore").replace("{b}", String(m.ask_eval.before_pass)).replace("{a}", String(m.ask_eval.after_pass)).replace(/\{n\}/g, String(m.ask_eval.questions))}
            </p>
            <p className="text-muted">{t("adnAskJudge")}</p>
            <p className="font-mono text-xs text-muted">
              {short(m.ask_eval.judge.before.adapted_id)} · {short(m.ask_eval.judge.after.adapted_id)}
            </p>
          </Card>
        </section>
      )}

      {ft && (
        <section aria-labelledby="adn-auto">
          <SectionTitle id="adn-auto">{t("adnAuto")}</SectionTitle>
          <Card className="space-y-1 text-sm">
            <p className="font-semibold">{ft.base} ({ft.method})</p>
            <p>{t("adnWin")} <strong>{pct(ft.best_win_rate_vs_base)}</strong> · <span className="font-mono text-xs" title={ft.run_id}>{short(ft.run_id)}</span></p>
            <Badge className="bg-brand-soft text-brand-dark">{ft.served_live ? t("hwServed") : t("hwNotServed")}</Badge>
            <p className="pt-1 text-muted">{ft.note}</p>
          </Card>
        </section>
      )}

      {m.features && (
        <section aria-labelledby="adn-use">
          <SectionTitle id="adn-use">{t("adnUses")}</SectionTitle>
          <ul className="grid gap-3 sm:grid-cols-2">
            {m.features.map((f) => (
              <li key={f.key} className="rounded-lg border border-line bg-white p-3 text-sm">
                <p className="font-semibold">{t(("adnF_" + f.key) as TKey)}</p>
                <p className="mt-1 break-all font-mono text-xs text-muted">{f.artifacts.map(shortIds).join(" · ")}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
