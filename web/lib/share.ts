import type { InvoiceStatus, NoticeExtraction, Reconciliation, ReplyDraft, Severity } from "./types";

// What the CA sees. It travels only inside the URL fragment, so no server ever receives it.
export interface SharePayload {
  v: 1;
  notice: {
    form: string | null; title: string | null; severity: Severity | null; gstin: string | null; name: string | null;
    ref: string | null; issued: string | null; due: string | null; period: string | null; total: number | null;
  };
  recon?: {
    counts: Partial<Record<InvoiceStatus, number>>; books: number; gstr2b: number;
    excess: number; noticeAmount: number | null; explained: number | null;
  };
  // [status, supplier name, supplier GSTIN, invoice no, invoice date, ITC at risk]
  rows?: [InvoiceStatus, string, string, string, string, number][];
  draft?: { form: string; subject: string; body: string; annexures: string[]; disclaimer: string };
}

export function buildShare(n: NoticeExtraction, recon?: Reconciliation, reply?: ReplyDraft): SharePayload {
  const p: SharePayload = {
    v: 1,
    notice: {
      form: n.form, title: n.form_title, severity: n.severity, gstin: n.gstin, name: n.legal_name,
      ref: n.reference_no, issued: n.issue_date, due: n.reply_due_date, period: n.tax_period?.label ?? null,
      total: n.amounts?.total ?? null,
    },
  };
  if (recon) {
    const s = recon.summary;
    p.recon = {
      counts: s.counts, books: s.books_count, gstr2b: s.gstr2b_count,
      excess: s.excess_itc, noticeAmount: s.notice_amount, explained: s.explained_amount,
    };
    p.rows = recon.rows
      .filter((r) => r.status !== "matched")
      .map((r) => [r.status, r.supplier_name, r.supplier_gstin, r.invoice_no, r.invoice_date, r.itc_at_risk]);
  }
  if (reply) {
    p.draft = { form: reply.form, subject: reply.subject, body: reply.body, annexures: reply.annexures, disclaimer: reply.disclaimer };
  }
  return p;
}

async function pipe(data: Uint8Array<ArrayBuffer>, ts: CompressionStream | DecompressionStream): Promise<Uint8Array> {
  const out = new Blob([data]).stream().pipeThrough(ts);
  return new Uint8Array(await new Response(out).arrayBuffer());
}

const toB64 = (b: Uint8Array) => {
  let s = "";
  for (const x of b) s += String.fromCharCode(x);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
};

const fromB64 = (s: string) => {
  const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(bin, (c) => c.charCodeAt(0));
};

export async function encodeShare(p: SharePayload): Promise<string> {
  const raw = new TextEncoder().encode(JSON.stringify(p));
  return toB64(await pipe(raw, new CompressionStream("deflate-raw")));
}

export async function decodeShare(s: string): Promise<SharePayload | null> {
  try {
    const raw = await pipe(fromB64(s) as Uint8Array<ArrayBuffer>, new DecompressionStream("deflate-raw"));
    const p = JSON.parse(new TextDecoder().decode(raw)) as SharePayload;
    return p.v === 1 && p.notice ? p : null;
  } catch {
    return null;
  }
}

export async function shareUrl(p: SharePayload): Promise<string> {
  return `${window.location.origin}/share#d=${await encodeShare(p)}`;
}
