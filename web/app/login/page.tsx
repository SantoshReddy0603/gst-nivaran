"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Briefcase, Loader2, ShieldCheck, Store } from "lucide-react";
import { extractSample } from "@/lib/api";
import { getProfile, saveProfile, type Role } from "@/lib/profile";
import { createNotice, isGstin, rememberGstin } from "@/lib/store";
import { useLang } from "@/lib/i18n";
import { Button } from "@/components/ui";
import { LangSelect } from "@/components/LangSelect";

const ROLES = [
  { role: "owner", icon: Store, title: "roleOwner", sub: "roleOwnerSub" },
  { role: "ca", icon: Briefcase, title: "roleCa", sub: "roleCaSub" },
] as const;

const GUEST_SAMPLE = "asmt10-itc";

export default function Login() {
  const { t } = useLang();
  const router = useRouter();
  const [role, setRole] = useState<Role>("owner");
  const [name, setName] = useState("");
  const [gstin, setGstin] = useState("");
  const [bad, setBad] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  function go(e: React.FormEvent) {
    e.preventDefault();
    if (role === "owner" && gstin.trim() && !isGstin(gstin)) return setBad(true);
    saveProfile({ role, name: name.trim() });
    if (role === "owner") rememberGstin(gstin);
    router.push(role === "ca" ? "/clients" : "/");
  }

  async function guest() {
    setBusy(true);
    setErr("");
    try {
      const n = await extractSample(GUEST_SAMPLE);
      if (!getProfile()) saveProfile({ role: "owner", name: "", guest: true });
      router.push(`/notice/${createNotice(n, GUEST_SAMPLE, true, false)}`);
    } catch (e) {
      setErr((e as Error).message);
      setBusy(false);
    }
  }

  const field = "min-h-12 w-full rounded-lg border border-line bg-white px-3";
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <section className="flex flex-col bg-brand px-5 py-6 text-white sm:px-10 lg:px-14 lg:py-12">
        <div className="flex items-center justify-between">
          <p className="flex items-center gap-2 text-lg font-bold">
            <span aria-hidden className="grid h-8 w-8 place-items-center rounded-lg bg-white text-sm text-brand">GN</span> GST Nivaran
          </p>
          <LangSelect />
        </div>
        <div className="lg:my-auto">
          <h1 className="mt-6 max-w-xl text-2xl font-bold leading-tight wrap-break-word sm:text-4xl">{t("tagline")}</h1>
          <p className="mt-4 hidden max-w-xl text-white/85 sm:block">{t("heroSub")}</p>
          <ol className="mt-6 hidden max-w-xl space-y-4 lg:block">
            {([["how1t", "how1"], ["how2t", "how2"], ["how3t", "how3"]] as const).map(([a, b], i) => (
              <li key={a} className="flex gap-3">
                <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-white/15 text-sm font-bold">{i + 1}</span>
                <span><span className="block font-semibold">{t(a)}</span><span className="block text-sm text-white/80">{t(b)}</span></span>
              </li>
            ))}
          </ol>
          <p className="mt-6 hidden text-sm text-white/80 lg:block" data-testid="impact">{t("impactStat")}</p>
        </div>
      </section>

      <section className="flex flex-col justify-center px-5 py-8 sm:px-10 lg:px-14">
        <form onSubmit={go} className="mx-auto w-full max-w-lg space-y-5" aria-labelledby="login-h">
          <div>
            <h2 id="login-h" className="text-2xl font-bold">{t("loginTitle")}</h2>
            <p className="text-muted">{t("loginWho")}</p>
          </div>
          <div role="radiogroup" aria-label={t("loginWho")} className="grid gap-3 sm:grid-cols-2">
            {ROLES.map(({ role: r, icon: Icon, title, sub }) => (
              <label key={r} className={`flex cursor-pointer items-start gap-3 rounded-xl border-2 p-4 focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-accent ${role === r ? "border-brand bg-brand-soft" : "border-line bg-white hover:border-brand"}`}>
                <input type="radio" name="role" value={r} checked={role === r} onChange={() => setRole(r)} className="sr-only" />
                <Icon className="mt-0.5 h-5 w-5 shrink-0 text-brand" aria-hidden />
                <span><span className="block font-semibold">{t(title)}</span><span className="block text-sm text-muted">{t(sub)}</span></span>
              </label>
            ))}
          </div>
          <div>
            <label htmlFor="who" className="mb-1 block text-sm font-semibold">{t("loginName")}</label>
            <input id="who" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} required autoComplete="organization" className={field} />
          </div>
          {role === "owner" && (
            <div>
              <label htmlFor="gstin" className="mb-1 block text-sm font-semibold">{t("loginGstin")}</label>
              <input
                id="gstin" value={gstin} onChange={(e) => { setGstin(e.target.value.toUpperCase()); setBad(false); }} maxLength={15}
                aria-invalid={bad} aria-describedby={bad ? "gstin-bad" : undefined} autoComplete="off" className={field}
              />
              {bad && <p id="gstin-bad" role="alert" className="mt-1 text-sm text-red-700">{t("loginGstinBad")}</p>}
            </div>
          )}
          <Button type="submit" variant="accent" size="lg" className="w-full">{t("loginGo")}</Button>
          <Button type="button" variant="outline" size="lg" className="w-full" onClick={guest} disabled={busy} data-testid="guest">
            {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} {t("loginGuest")}
          </Button>
          {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
          <p className="flex items-start gap-2 text-sm text-muted"><ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /> {t("loginNote")}</p>
        </form>
      </section>
    </div>
  );
}
