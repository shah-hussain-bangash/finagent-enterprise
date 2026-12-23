"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { PortalIcon } from "@/components/PortalIcon";

const PLANNED_GROUPS = [
  { label: "Investigation", items: [
    ["Customer-source integrations", 5, "/cases"],
    ["Transaction monitoring", 6, "/operations"], ["Sanctions screening", 18, "/audit"],
    ["Relationship explorer", 5, "/capabilities"],
  ] },
  { label: "Review and reporting", items: [
    ["Regulatory reporting", 11, "/audit"],
    ["Quality assurance", 20, "/evaluations"],
  ] },
  { label: "Oversight", items: [
    ["Rules management", 7, "/admin"], ["AI governance", 17, "/evaluations"],
    ["Data quality", 18, "/capabilities"], ["Reports and insights", 14, "/operations"],
    ["Security center", 19, "/audit"],
  ] },
] as const;

export function MainNavigation({ items, showAuthenticator = false, canPublishPolicy = false }: { items: { href: string; label: string }[]; showAuthenticator?: boolean; canPublishPolicy?: boolean }) {
  const pathname = usePathname();
  return <nav aria-label="Main">
    {items.map(({ href, label }) => {
      const current = pathname === href || (href !== "/" && pathname?.startsWith(`${href}/`));
      return <Link key={href} href={href} aria-current={current ? "page" : undefined}
        className={href === "/workspace" ? "workspace-nav-button" : undefined}><PortalIcon name={href} className="portal-nav-icon" /><span>{label}</span></Link>;
    })}
    {items.some(item => item.href === "/capabilities") && <details className="portal-planned-nav">
      <summary>Additional areas <small>Scope</small></summary>
      <section aria-label="Available connected views">
        <h2>Connected views</h2>
        {items.some(item => item.href === "/cases") && <>
          <Link href="/workspace/customer-intelligence"><PortalIcon name="/cases" className="portal-nav-icon" /><span>Customer intelligence <small>recorded</small></span></Link>
          <Link href="/workspace/recorded-sanctions"><PortalIcon name="/audit" className="portal-nav-icon" /><span>Sanctions sources <small>recorded</small></span></Link>
          <Link href="/workspace/evidence-briefing"><PortalIcon name="/policies" className="portal-nav-icon" /><span>Evidence library <small>read only</small></span></Link>
          <Link href="/workspace/evidence-briefing#evidence-quality"><PortalIcon name="/capabilities" className="portal-nav-icon" /><span>Data quality <small>case gaps</small></span></Link>
          <Link href="/workspace/recorded-transactions"><PortalIcon name="/operations" className="portal-nav-icon" /><span>Transactions <small>recorded</small></span></Link>
          <Link href="/workspace/recorded-transactions"><PortalIcon name="/capabilities" className="portal-nav-icon" /><span>Counterparty activity <small>recorded</small></span></Link>
        </>}
        {items.some(item => item.href === "/approvals") && <Link href="/approvals"><PortalIcon name="/approvals" className="portal-nav-icon" /><span>Review center</span></Link>}
        {items.some(item => item.href === "/evaluations") && <Link href="/workspace/evaluation-comparison"><PortalIcon name="/evaluations" className="portal-nav-icon" /><span>Quality assurance <small>recorded evaluations</small></span></Link>}
        {items.some(item => item.href === "/operations") && <Link href="/operations#dashboard-heading"><PortalIcon name="/operations" className="portal-nav-icon" /><span>Reports and insights <small>operations</small></span></Link>}
        {showAuthenticator && <Link href="/security"><PortalIcon name="/audit" className="portal-nav-icon" /><span>Security center <small>account</small></span></Link>}
        {canPublishPolicy && <Link href="/policies/admin"><PortalIcon name="/policies" className="portal-nav-icon" /><span>Policy administration</span></Link>}
      </section>
      <p>Planned or under review</p>
      {PLANNED_GROUPS.map(group => <section key={group.label} aria-label={group.label}>
        <h2>{group.label}</h2>
        {group.items.map(([label, area, icon]) => <Link key={label} href={`/capabilities#capability-${area}`}>
          <PortalIcon name={icon} className="portal-nav-icon" /><span>{label}</span>
        </Link>)}
      </section>)}
    </details>}
  </nav>;
}
