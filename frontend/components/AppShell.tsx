"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

const navItems: Array<{ href: string; label: string; icon: IconName }> = [
  { href: "/profile", label: "基本資料", icon: "user" },
  { href: "/daily-checkin", label: "每日簽到", icon: "calendar" },
  { href: "/skin-report", label: "膚況分析報告", icon: "chart" },
  { href: "/tomods", label: "三友專區", icon: "store" }
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();

  if (pathname === "/login") return <>{children}</>;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-window-dots" aria-hidden="true"><i/><i/><i/></div>
        <Link href="/" className="brand" aria-label="回到 BLINK AI 首頁">
          <span className="brand-main">BLINK AI</span>
          <span className="brand-sub">MY BEAUTY COMPANION</span>
        </Link>

        <div className="sidebar-ribbon">♡ BEAUTY MENU ♡</div>

        <nav className="nav-list" aria-label="主要導覽">
          {navItems.map((item) => {
            const active = pathname === item.href;
            return (
              <Link key={item.href} href={item.href} className={`nav-item ${active ? "is-active" : ""}`}>
                <span className="nav-icon"><Icon name={item.icon}/></span>
                <span>{item.label}</span>
                <span className="nav-arrow">›</span>
              </Link>
            );
          })}
        </nav>

        <div className="sidebar-mini-card">
          <span>今日小提醒</span>
          <strong>先保濕，再觀察。</strong>
          <p>一次只調整一項保養習慣，更容易找到肌膚變化原因。</p>
        </div>

        <div className="sidebar-footer">
          <Link href="/login"><Icon name="logout"/> 登出</Link>
          <span>BLINK AI © 2026</span>
        </div>
      </aside>

      <main className="main-content">
        <div className="main-topbar">
          <div className="mini-logo">BLINK ♡</div>
          <div className="topbar-charms" aria-hidden="true"><span>✦</span><span>♡</span><span>✦</span></div>
          <div className="topbar-pill">BEAUTY MODE ON</div>
        </div>
        {children}
      </main>
    </div>
  );
}
