import { extractSample, sampleReconcile } from "./api";
import { byDue, stakeOf } from "@/components/NoticeStats";
import { createNotice, updateNotice } from "./store";
import type { StoredNotice } from "./types";

export interface Client { key: string; name: string; gstin: string; notices: StoredNotice[]; stake: number }

// One client per GSTIN (or per name when the GSTIN could not be read), the nearest deadline first, then the larger amount.
export function groupClients(list: StoredNotice[]): Client[] {
  const m = new Map<string, StoredNotice[]>();
  list.forEach((n) => {
    const k = n.notice.gstin || n.notice.legal_name || n.id;
    m.set(k, [...(m.get(k) ?? []), n]);
  });
  const due = (c: Client) => (c.notices[0].filed ? "9999" : c.notices[0].notice.reply_due_date ?? "9999");
  return [...m].map(([key, ns]) => {
    const notices = [...ns].sort(byDue);
    return {
      key, notices, stake: stakeOf(ns),
      name: ns.find((n) => n.notice.legal_name)?.notice.legal_name ?? "",
      gstin: ns[0].notice.gstin ?? "",
    };
  }).sort((a, b) => due(a).localeCompare(due(b)) || b.stake - a.stake);
}

// Made-up clients around the built-in sample notices, so the page can be tried without real files.
const DEMO = [
  { name: null, gstin: null, samples: ["asmt10-itc"] },
  { name: "SAMPLE KIRANA STORES", gstin: "29AAAPK1111K1Z2", samples: ["reg17-nonfiling"] },
  { name: "DEMO GARMENTS LLP", gstin: "29AAAFG2222G1ZU", samples: ["drc01b-outward", "drc01a-itc"] },
  { name: "TEST HARDWARE MART", gstin: "29AAACT4444T1ZK", samples: ["drc01-scn"] },
];

export async function loadDemoClients() {
  for (const c of DEMO) {
    for (const s of c.samples) {
      const n = await extractSample(s);
      const id = createNotice(c.gstin ? { ...n, legal_name: c.name, gstin: c.gstin } : n, s, s === "asmt10-itc", s === "drc01b-outward");
      if (s === "asmt10-itc") updateNotice(id, { reconciliation: await sampleReconcile(s) });
    }
  }
}
