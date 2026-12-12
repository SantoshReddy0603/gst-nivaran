"use client";
import { useMemo, useSyncExternalStore } from "react";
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

function writeAll(list: StoredNotice[]) {
  localStorage.setItem(KEY, JSON.stringify(list));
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
