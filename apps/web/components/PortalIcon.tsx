import type { ReactNode } from "react";

const ICONS: Record<string, ReactNode> = {
  "/": <><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /></>,
  "/cases": <><path d="M4 7h16v12H4zM8 7V5h8v2" /><path d="M4 12h16M10 12v2h4v-2" /></>,
  "/alerts/inbox": <><path d="M4 6h16l2 11v3H2v-3L4 6z" /><path d="M2 16h6l2 2h4l2-2h6M12 3v7M9.5 7.5 12 10l2.5-2.5" /></>,
  "/capabilities": <><path d="M12 2 3.5 6.8v10.4L12 22l8.5-4.8V6.8z" /><path d="m3.5 6.8 8.5 4.9 8.5-4.9M12 11.7V22" /></>,
  "/approvals": <><path d="M5 4h14v16H5zM8 4V2h8v2" /><path d="m8 12 2.5 2.5L16 9" /></>,
  "/escalations": <><path d="M12 3 2.5 20h19L12 3zM12 9v5" /><circle cx="12" cy="17" r=".7" fill="currentColor" stroke="none" /></>,
  "/policies": <><path d="M5 3h10l4 4v14H5zM15 3v4h4M8 11h8M8 15h6" /><circle cx="17.5" cy="17.5" r="3" /><path d="m20 20 2 2" /></>,
  "/operations": <><path d="M3 12h4l2-6 4 12 2-6h6" /><circle cx="12" cy="12" r="10" /></>,
  "/workspace": <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M9 4v16M3 9h18" /></>,
  "/audit": <><path d="M5 3h14v18H5zM8 7h8M8 11h8M8 15h5" /><path d="m14 18 2 2 4-4" /></>,
  "/evaluations": <><path d="M4 20h16M6 17v-5M12 17V7M18 17V3" /><circle cx="6" cy="10" r="1" /><circle cx="12" cy="5" r="1" /></>,
  "/admin": <><circle cx="12" cy="8" r="3" /><path d="M6 20v-2a6 6 0 0 1 12 0v2M19 5v4M17 7h4" /></>,
};

export function PortalIcon({ name, className }: { name: string; className?: string }) {
  const shape = name === "brand" ? <><path d="M12 2 20 5v6c0 5-3.4 8.7-8 11-4.6-2.3-8-6-8-11V5z" /><path d="m8.5 12 2.2 2.2 4.8-5" /></> : ICONS[name];
  if (!shape) return null;
  return <svg aria-hidden="true" focusable="false" className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{shape}</svg>;
}
