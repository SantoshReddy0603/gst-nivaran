"use client";
import { useMemo, useSyncExternalStore } from "react";

// Who is using the app. There is no account and no password: this stays in the browser and only changes what is shown.
export type Role = "owner" | "ca";
export interface Profile { role: Role; name: string; guest?: boolean }

const KEY = "gstn.profile";
const EVT = "gstn-profile";

const parse = (raw: string | null): Profile | null => {
  try {
    const p = JSON.parse(raw || "null") as Profile | null;
    return p && (p.role === "owner" || p.role === "ca") ? p : null;
  } catch {
    return null;
  }
};

export const getProfile = (): Profile | null => parse(localStorage.getItem(KEY));

export function saveProfile(p: Profile | null) {
  if (p) localStorage.setItem(KEY, JSON.stringify(p));
  else localStorage.removeItem(KEY);
  window.dispatchEvent(new Event(EVT));
}

function subscribe(cb: () => void) {
  window.addEventListener(EVT, cb);
  window.addEventListener("storage", cb);
  return () => {
    window.removeEventListener(EVT, cb);
    window.removeEventListener("storage", cb);
  };
}

// undefined while the page loads, null when nobody has signed in
export function useProfile(): Profile | null | undefined {
  const raw = useSyncExternalStore(subscribe, () => localStorage.getItem(KEY) ?? "", () => undefined);
  return useMemo(() => (raw === undefined ? undefined : parse(raw)), [raw]);
}
