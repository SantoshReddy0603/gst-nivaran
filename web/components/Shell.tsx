"use client";
import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BookOpen, CircleHelp, Cpu, FileSearch, FilePen, Inbox, LayoutDashboard, Menu, Receipt, ScanLine, ShieldAlert, Truck, UserRound, Users, X,
} from "lucide-react";
import { useProfile } from "@/lib/profile";
import { useLang, type TKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { Footer } from "./Footer";
import { LangSelect } from "./LangSelect";

type Item = { href: string; key?: TKey; label?: string; icon: typeof Inbox; ca?: boolean };

const GROUPS: { title: TKey; items: Item[] }[] = [
  { title: "navWork", items: [
    { href: "/", key: "navHome", icon: LayoutDashboard },
    { href: "/clients", key: "navClients", icon: Users, ca: true },
    { href: "/inbox", key: "myNotices", icon: Inbox },
    { href: "/suppliers", key: "navSuppliers", icon: Truck },
  ] },
  { title: "navTools", items: [
    { href: "/read", key: "navRead", icon: ScanLine },
    { href: "/match", key: "navMatch", icon: FileSearch },
    { href: "/early", key: "navEarly", icon: ShieldAlert },
    { href: "/outward", key: "outwardOpen", icon: Receipt },
    { href: "/draft", key: "navDraft", icon: FilePen },
  ] },
  { title: "navLearn", items: [
    { href: "/read#samples", key: "navSamples", icon: BookOpen },
    { href: "/how-it-works", key: "howItWorks", icon: CircleHelp },
    { href: "/adaption", label: "Adaption", icon: Cpu },
  ] },
];

// the page that stands for this address in the menu
const activeFor = (path: string) =>
  path.endsWith("/reconcile") ? "/match" : path.endsWith("/reply") ? "/draft" : path.startsWith("/notice/") ? "/inbox" : path;

function MenuLinks({ onPick }: { onPick?: () => void }) {
  const { t } = useLang();
  const path = activeFor(usePathname());
  const ca = useProfile()?.role === "ca";
  return (
    <>
      {GROUPS.map((g) => (
        <div key={g.title} className="mt-5">
          <p className="px-3 pb-1 text-xs font-semibold uppercase tracking-wide text-white/70">{t(g.title)}</p>
          <ul className="space-y-0.5">
            {g.items.filter((i) => !i.ca || ca).map(({ href, key, label, icon: Icon }) => {
              const on = href === path;
              return (
                <li key={href}>
                  <Link
                    href={href} onClick={onPick} aria-current={on ? "page" : undefined}
                    className={cn("flex min-h-10 items-center gap-3 rounded-lg px-3 py-1.5 text-sm font-medium", on ? "bg-white text-brand-dark" : "text-white/90 hover:bg-white/10")}
                  >
                    <Icon className="h-4 w-4 shrink-0" aria-hidden /> {key ? t(key) : label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </>
  );
}

function Logo({ dark }: { dark?: boolean }) {
  return (
    <Link href="/" aria-label="GST Nivaran home" className={cn("flex items-center gap-2 font-bold", dark ? "text-white" : "text-brand")}>
      <span aria-hidden className={cn("grid h-8 w-8 place-items-center rounded-lg text-sm", dark ? "bg-white text-brand-dark" : "bg-brand text-white")}>GN</span>
      <span className="text-lg">GST Nivaran</span>
    </Link>
  );
}

function Who() {
  const { t } = useLang();
  const p = useProfile();
  if (p === undefined) return null;
  const role = p && (p.guest ? t("loginGuestName") : t(p.role === "ca" ? "roleCa" : "roleOwner"));
  return (
    <Link href="/login" data-testid="who" title={t("loginSwitch")} className="flex min-h-10 min-w-0 items-center gap-2 rounded-lg border border-line bg-white px-2 text-sm hover:bg-brand-soft sm:px-3">
      <UserRound className="h-4 w-4 shrink-0 text-brand" aria-hidden />
      <span className="hidden max-w-56 truncate sm:inline">{p ? <>{p.name && <b className="font-semibold">{p.name} &middot; </b>}{role}</> : t("loginTitle")}</span>
      <span className="sr-only">{t("loginSwitch")}</span>
    </Link>
  );
}

const TABS: Item[] = [GROUPS[0].items[0], GROUPS[1].items[0], GROUPS[0].items[2]];

export function Shell({ children }: { children: React.ReactNode }) {
  const { t } = useLang();
  const real = usePathname();
  const path = activeFor(real);
  const [open, setOpen] = useState(false);
  if (real === "/login") return <main id="main">{children}</main>;
  return (
    <div className="lg:flex">
      <nav aria-label="Main" className="sticky top-0 hidden h-screen w-60 shrink-0 overflow-y-auto bg-brand-dark px-3 py-5 lg:block">
        <div className="px-3"><Logo dark /></div>
        <MenuLinks />
      </nav>

      <div className="flex min-h-screen min-w-0 flex-1 flex-col pb-16 lg:pb-0">
        <header className="sticky top-0 z-30 border-b border-line bg-white/95 backdrop-blur">
          <div className="mx-auto flex max-w-5xl items-center gap-2 px-4 py-2.5">
            <div className="mr-auto lg:hidden"><Logo /></div>
            <div className="ml-auto flex min-w-0 items-center gap-2"><LangSelect /><Who /></div>
          </div>
        </header>
        <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-4 py-6 sm:py-8">{children}</main>
        <Footer />
      </div>

      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-4 border-t border-line bg-white lg:hidden">
        {TABS.map(({ href, key, icon: Icon }) => (
          <Link key={href} href={href} aria-current={href === path ? "page" : undefined} className={cn("flex min-h-14 min-w-0 flex-col items-center justify-center gap-0.5 px-1 text-center text-xs font-medium leading-tight", href === path ? "text-brand" : "text-muted")}>
            <Icon className="h-5 w-5" aria-hidden /> {t(key!)}
          </Link>
        ))}
        <button type="button" aria-expanded={open} onClick={() => setOpen(true)} className="flex min-h-14 cursor-pointer flex-col items-center justify-center gap-0.5 text-xs font-medium text-muted">
          <Menu className="h-5 w-5" aria-hidden /> {t("navMore")}
        </button>
      </nav>

      {open && (
        <div role="dialog" aria-modal="true" aria-label={t("navMore")} onKeyDown={(e) => e.key === "Escape" && setOpen(false)} className="fixed inset-0 z-50 overflow-y-auto bg-brand-dark px-4 py-4 lg:hidden">
          <div className="flex items-center justify-between">
            <span onClick={() => setOpen(false)}><Logo dark /></span>
            <button type="button" autoFocus onClick={() => setOpen(false)} aria-label={t("navClose")} className="grid h-11 w-11 cursor-pointer place-items-center rounded-lg text-white hover:bg-white/10">
              <X className="h-5 w-5" aria-hidden />
            </button>
          </div>
          <MenuLinks onPick={() => setOpen(false)} />
        </div>
      )}
    </div>
  );
}
