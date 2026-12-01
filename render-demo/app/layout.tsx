import type { ReactNode } from "react";
import "./workspace.css";

export const metadata = { title: "FinAgent Enterprise | Synthetic Preview", description: "Interactive synthetic interface preview; no live financial data." };
export default function Layout({ children }: { children: ReactNode }) { return <html lang="en"><body style={{margin: 0}}>{children}</body></html>; }
