import type { Severity } from "@/lib/types";
import { useLang } from "@/lib/i18n";
import type { TKey } from "@/lib/i18n";
import { Badge } from "./ui";

const MAP: Record<Severity, { label: TKey; cls: string }> = {
  scrutiny: { label: "sevScrutiny", cls: "bg-sky-100 text-sky-900" },
  pre_demand: { label: "sevDemand", cls: "bg-amber-100 text-amber-900" },
  demand: { label: "sevDemand", cls: "bg-orange-100 text-orange-900" },
  cancellation: { label: "sevCancellation", cls: "bg-rose-100 text-rose-900" },
  compliance: { label: "sevCompliance", cls: "bg-violet-100 text-violet-900" },
};

export function SeverityBadge({ severity }: { severity: Severity | null }) {
  const { t } = useLang();
  if (!severity) return null;
  const m = MAP[severity];
  return <Badge className={m.cls}>{t(m.label)}</Badge>;
}
