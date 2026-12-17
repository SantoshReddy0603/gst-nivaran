"use client";
import { useEffect } from "react";

// Registers the service worker that keeps the app usable without a network.
export function OfflineShell() {
  useEffect(() => {
    if (process.env.NODE_ENV === "production" && "serviceWorker" in navigator) {
      navigator.serviceWorker.register(`/sw.js?v=${process.env.NEXT_PUBLIC_BUILD}`).catch(() => {});
    }
  }, []);
  return null;
}
