import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import "./mobile-overrides.css";
import { AppShell } from "@/components/AppShell";

export const metadata: Metadata = {
  title: "BLINK AI",
  description: "薄荷綠、咖啡色與紫色的少女復古藥妝 AI 介面"
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-Hant">
      <body><AppShell>{children}</AppShell></body>
    </html>
  );
}
