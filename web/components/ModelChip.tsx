"use client";
import { Cpu } from "lucide-react";
import { useLang } from "@/lib/i18n";
import { modelLabel } from "@/lib/utils";

// provenance line: what produced the text or fields shown next to it
export function ModelChip({ kind, model }: { kind: "read" | "explain"; model: string | null | undefined }) {
  const { t } = useLang();
  if (!model || model === "mock") return null;
  const rules = model === "rules";
  const text = kind === "read"
    ? rules ? t("readByRules") : t("readBy").replace("{m}", modelLabel(model))
    : rules ? t("explainedRules") : t("explainedBy").replace("{m}", modelLabel(model));
  return (
    <p data-testid={`chip-${kind}`} className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-line bg-paper px-3 py-1 text-xs text-muted">
      <Cpu className="h-3.5 w-3.5 shrink-0" aria-hidden /> <span className="min-w-0">{text}</span>
    </p>
  );
}
