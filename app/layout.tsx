import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import "./mobile-overrides.css";
import { AppShell } from "@/components/AppShell";
import { SpeedInsights } from "@vercel/speed-insights/next";

const siteDescription = "最懂你的美妝小助手!";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export const metadata: Metadata = {
  metadataBase: new URL("https://www.blinkai.tw"),
  title: "BLINK AI",
  description: siteDescription,
  openGraph: {
    title: "BLINK AI",
    description: siteDescription,
    url: "https://www.blinkai.tw/",
    siteName: "BLINK AI",
    locale: "zh_TW",
    type: "website",
  },
  twitter: {
    card: "summary",
    title: "BLINK AI",
    description: siteDescription,
  },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-Hant">
      <body>
        <AppShell>{children}</AppShell>
        <SpeedInsights />
      </body>
    </html>
  );
}
