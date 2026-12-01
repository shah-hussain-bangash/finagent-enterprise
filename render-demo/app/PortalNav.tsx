export default function PortalNav({ current }: { current: "overview" | "capabilities" | "use-cases" }) {
  return <aside className="demo-nav">
    <strong>FinAgent Enterprise</strong><span>PORTAL PREVIEW</span>
    <a href="/portal/" aria-current={current === "overview" ? "page" : undefined}>Overview</a>
    <a href="/use-cases/" aria-current={current === "use-cases" ? "page" : undefined}>Use cases</a>
    <a href="/workspace/?view=Cases">Case queue · sample</a>
    <a href="/workspace/?view=Documents">Documents · sample</a>
    <a href="/workspace/?view=Approvals">Reviews · sample</a>
    <a href="/workspace/?view=Supervisor">Operations · sample</a>
    <a href="/workspace/?view=Policies%20%26%20evaluations">Policies · sample</a>
    <a href="/workspace/?view=Security">Security · sample</a>
    <a href="/capabilities/" aria-current={current === "capabilities" ? "page" : undefined}>Capabilities</a>
    <a href="/workspace/">Workspace preview →</a><a href="/">Exit demo</a>
  </aside>;
}
