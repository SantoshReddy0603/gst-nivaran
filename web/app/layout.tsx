import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { LangProvider } from "@/lib/i18n";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import { OfflineShell } from "@/components/OfflineShell";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "https://gst-nivaran.vercel.app"),
  title: "GST Nivaran: understand your GST notice",
  description: "Understand your GST notice. Find the mismatch. Reply on time.",
  manifest: "/manifest.webmanifest",
  openGraph: {
    title: "GST Nivaran: understand your GST notice",
    description: "Understand your GST notice. Find the mismatch. Reply on time.",
    siteName: "GST Nivaran",
    type: "website",
    images: [{ url: "/icon-512.png", width: 512, height: 512, alt: "GST Nivaran" }],
  },
  twitter: { card: "summary", title: "GST Nivaran: understand your GST notice", images: ["/icon-512.png"] },
  icons: { icon: "/icon-192.png", apple: "/icon-192.png" },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#0f5c63" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="flex min-h-screen flex-col">
        <OfflineShell />
        <LangProvider>
          <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-white focus:p-3">Skip to content</a>
          <Header />
          <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-4 py-6 sm:py-8">{children}</main>
          <Footer />
        </LangProvider>
      </body>
    </html>
  );
}
