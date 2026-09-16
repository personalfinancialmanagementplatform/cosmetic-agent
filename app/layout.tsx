import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import "./mobile-overrides.css";
import { AppShell } from "@/components/AppShell";

export const metadata: Metadata = {
  title: "BLINK AI",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-Hant">
      <body><AppShell>{children}</AppShell></body>
    </html>
  );
}
