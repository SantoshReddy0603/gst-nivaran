import type { Severity } from "@/lib/types";
import { Badge } from "./ui";

const MAP: Record<Severity, { label: string; cls: string }> = {
  scrutiny: { label: "Scrutiny", cls: "bg-sky-100 text-sky-900" },
  pre_demand: { label: "Pre-demand", cls: "bg-amber-100 text-amber-900" },
  demand: { label: "Demand", cls: "bg-orange-100 text-orange-900" },
  cancellation: { label: "Cancellation", cls: "bg-rose-100 text-rose-900" },
  compliance: { label: "Compliance", cls: "bg-violet-100 text-violet-900" },
};

export function SeverityBadge({ severity }: { severity: Severity | null }) {
  if (!severity) return null;
  const m = MAP[severity];
  return <Badge className={m.cls}>{m.label}</Badge>;
}
