"use client";
import { useMemo, useSyncExternalStore } from "react";
import { getProfile } from "./profile";
import type { NoticeStatus, StoredNotice } from "./types";

const KEY = "gstn.notices.v1";
const EVT = "gstn-store";

function readAll(): StoredNotice[] {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "[]");
  } catch {
    return [];
  }
}

// Saves the list. When the browser is out of space, the invoice rows of the oldest notice go first,
// then the oldest notice itself, until the save fits (the newest notice is always kept).
function writeAll(list: StoredNotice[]) {
  let rows = list;
  for (;;) {
    try {
      localStorage.setItem(KEY, JSON.stringify(rows));
      break;
    } catch {
      const oldest = [...rows].sort((a, b) => a.createdAt - b.createdAt);
      const big = oldest.find((n) => n.reconciliation?.rows.length);
      if (big) {
        rows = rows.map((n) => (n === big ? { ...n, reconciliation: { ...n.reconciliation!, rows: [] } } : n));
      } else if (rows.length > 1) {
        rows = rows.filter((n) => n !== oldest[0]);
      } else {
        break;
      }
    }
  }
  window.dispatchEvent(new Event(EVT));
}

export function listNotices(): StoredNotice[] {
  return readAll().sort((a, b) => b.createdAt - a.createdAt);
}

export function getNotice(id: string): StoredNotice | undefined {
  return readAll().find((n) => n.id === id);
}

export function saveNotice(n: StoredNotice) {
  const all = readAll().filter((x) => x.id !== n.id);
  all.push(n);
  writeAll(all);
}

export function updateNotice(id: string, patch: Partial<StoredNotice>) {
  const n = getNotice(id);
  if (n) saveNotice({ ...n, ...patch });
}

export function deleteNotice(id: string) {
  writeAll(readAll().filter((x) => x.id !== id));
}

export function newId(): string {
  return Math.random().toString(36).slice(2, 10);
}

export function createNotice(notice: StoredNotice["notice"], sampleId?: string, hasRecon?: boolean, hasOutward?: boolean): string {
  const id = newId();
  saveNotice({ id, createdAt: Date.now(), sampleId, hasRecon, hasOutward, notice, explanations: {} });
  return id;
}

export function statusOf(n: StoredNotice): NoticeStatus {
  if (n.filed) return "filed";
  if (n.reply) return "drafted";
  if (n.reconciliation) return "reconciled";
  return "new";
}

function subscribe(cb: () => void) {
  window.addEventListener(EVT, cb);
  window.addEventListener("storage", cb);
  return () => {
    window.removeEventListener(EVT, cb);
    window.removeEventListener("storage", cb);
  };
}
const raw = () => localStorage.getItem(KEY) ?? "[]";
const serverRaw = () => null;

function useRaw(): string | null {
  return useSyncExternalStore(subscribe, raw, serverRaw);
}

// Returns undefined while loading, null when the notice does not exist.
export function useNotice(id: string) {
  const r = useRaw();
  return useMemo(() => {
    if (r === null) return undefined;
    try {
      return (JSON.parse(r) as StoredNotice[]).find((x) => x.id === id) ?? null;
    } catch {
      return null;
    }
  }, [r, id]);
}

export function useNotices() {
  const r = useRaw();
  return useMemo(() => {
    if (r === null) return undefined;
    try {
      return (JSON.parse(r) as StoredNotice[]).sort((a, b) => b.createdAt - a.createdAt);
    } catch {
      return [];
    }
  }, [r]);
}

// The GSTIN the user last replied under; a notice for another GSTIN is flagged by the authenticity check.
// A CA handles many GSTINs, so nothing is remembered or flagged for that role.
const MINE = "gstn.mygstin";
export const getMyGstin = (): string => (getProfile()?.role === "ca" ? "" : localStorage.getItem(MINE) ?? "");
export const isGstin = (g: string): boolean => /^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]$/.test(g.trim().toUpperCase());
export function rememberGstin(g: string) {
  const v = g.trim().toUpperCase();
  if (isGstin(v) && getProfile()?.role !== "ca") localStorage.setItem(MINE, v);
}
