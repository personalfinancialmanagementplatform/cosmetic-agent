import type { ReactNode, SVGProps } from "react";

export type IconName =
  | "home"
  | "user"
  | "calendar"
  | "chart"
  | "knowledge"
  | "chat"
  | "search"
  | "clipboard"
  | "sparkle"
  | "send"
  | "store"
  | "heart"
  | "edit"
  | "arrow"
  | "gift"
  | "lock"
  | "key"
  | "check"
  | "refresh"
  | "logout";

export function Icon({ name, variant, ...props }: SVGProps<SVGSVGElement> & { name: IconName; variant?: "home" | "sidebar" }) {
  const common = {
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: variant && ["knowledge", "clipboard", "chat", "store"].includes(name) ? 1.75 : 1.9,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const
  };

  const paths: Record<IconName, ReactNode> = {
    home: <><path d="m3 11 9-8 9 8"/><path d="M5 10v11h14V10"/><path d="M9 21v-7h6v7"/></>,
    user: <><circle cx="12" cy="7" r="4"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0"/></>,
    calendar: <><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4M17 3v4M3 10h18"/><path d="m8 15 2 2 5-5"/></>,
    knowledge: <><path d="m6.42 6.42 3.99 3.99m3.18 3.18 3.99 3.99M17.58 6.42l-3.99 3.99m-3.18 3.18-3.99 3.99"/>
  <circle cx="5" cy="5" r="2"/>
  <circle cx="19" cy="5" r="2"/>
  <circle cx="12" cy="12" r="2.25"/>
  <circle cx="5" cy="19" r="2"/>
  <circle cx="19" cy="19" r="2"/></>,
    chart: <><path d="M4 20V10M10 20V4M16 20v-7M22 20V7"/><path d="m3 12 6-6 6 4 6-7"/></>,
    chat: variant ? <><path d="M8 5h8a4 4 0 0 1 4 4v4a4 4 0 0 1-4 4H9l-5 3V9a4 4 0 0 1 4-4Z"/>
  <g fill="currentColor" stroke="none">
    <circle cx="8.5" cy="11" r=".8"/>
    <circle cx="12" cy="11" r=".8"/>
    <circle cx="15.5" cy="11" r=".8"/>
  </g></> : <><path d="M21 15a4 4 0 0 1-4 4H8l-5 3 1.5-5A8 8 0 1 1 21 15Z"/><path d="M8 11h.01M12 11h.01M16 11h.01"/></>,
    search: <><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></>,
    clipboard: variant ? <><path d="M8.5 5.5H8A2.5 2.5 0 0 0 5.5 8v10A2.5 2.5 0 0 0 8 20.5h8a2.5 2.5 0 0 0 2.5-2.5V8A2.5 2.5 0 0 0 16 5.5h-.5"/>
  <rect x="8.5" y="3.5" width="7" height="4" rx="1.25"/>
  <path d="M9 11h6M9 14h2.5m1 2 1.5 1.5 2.5-2.5"/></> : <><rect x="5" y="4" width="14" height="17" rx="3"/><path d="M9 4.5V3h6v1.5M9 10h6M9 14h3"/><path d="m14.5 17 1.5 1.5 3-3"/></>,
    sparkle: <><path d="m12 3 1.5 4.5L18 9l-4.5 1.5L12 15l-1.5-4.5L6 9l4.5-1.5L12 3Z"/><path d="m19 14 .8 2.2L22 17l-2.2.8L19 20l-.8-2.2L16 17l2.2-.8L19 14Z"/></>,
    send: <><path d="m22 2-7 20-4-9-9-4 20-7Z"/><path d="M22 2 11 13"/></>,
    store: variant === "sidebar" ? <><path d="M5 4.5h14l1.5 5h-17L5 4.5Zm4.5 0v5m5-5v5M5 9.5v11h14v-11"/>
  <path d="M9.5 20.5V14h5v6.5"/></> : <><path d="M4 10v10h16V10"/><path d="M3 4h18l-1 6a3 3 0 0 1-5 1 3 3 0 0 1-6 0 3 3 0 0 1-5-1L3 4Z"/><path d="M9 20v-5h6v5"/></>,
    heart: <path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.6a5.5 5.5 0 0 0 1-8.8Z"/>,
    edit: <><path d="M12 20h9"/><path d="m16.5 3.5 4 4L8 20l-5 1 1-5L16.5 3.5Z"/></>,
    arrow: <><path d="M5 12h14"/><path d="m13 6 6 6-6 6"/></>,
    gift: <><rect x="3" y="8" width="18" height="13" rx="2"/><path d="M12 8v13M3 12h18"/><path d="M12 8H7.5a2.5 2.5 0 1 1 2.1-3.8L12 8Zm0 0h4.5a2.5 2.5 0 1 0-2.1-3.8L12 8Z"/></>,
    lock: <><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></>,
    key: <><circle cx="7" cy="12" r="3.25"/><path d="M10.25 12H21M17 12v3M14 12v2"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    refresh: <><path d="M20 7h-5V2"/><path d="M20 7a8 8 0 1 0 1 7"/></>,
    logout: <><path d="M10 17l5-5-5-5"/><path d="M15 12H3"/><path d="M14 3h5a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-5"/></>
  };

  return <svg aria-hidden="true" {...common} {...props}>{paths[name]}</svg>;
}
