"use client";
import { useState } from "react";
import { useLang } from "@/lib/i18n";

// File picker with a translated button and file name; the real input stays on top, invisible, so clicks and tests reach it.
export function FileField({ id, testId, accept, multiple, onFiles }: {
  id: string; testId: string; accept: string; multiple?: boolean; onFiles: (f: File[]) => void;
}) {
  const { t } = useLang();
  const [names, setNames] = useState("");
  return (
    <div className="relative flex min-h-11 items-center gap-3 rounded-lg border border-line p-2 text-sm focus-within:ring-2 focus-within:ring-brand">
      <input
        id={id} data-testid={testId} type="file" multiple={multiple} accept={accept}
        className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          setNames(files.map((f) => f.name).join(", "));
          onFiles(files);
        }}
      />
      <span className="shrink-0 rounded-md bg-brand-soft px-3 py-1.5 font-semibold text-brand">{t("chooseFile")}</span>
      <span className="min-w-0 truncate text-muted">{names || t("fileNone")}</span>
    </div>
  );
}
