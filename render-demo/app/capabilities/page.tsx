import { CAPABILITIES, CAPABILITY_DETAILS } from "../../lib/capability-map";
import PortalNav from "../PortalNav";

// Only link areas with a corresponding illustrative screen in this static demo.
const sampleViews: readonly (string | null)[] = [
  "Dashboard", "Cases", "Cases", "Cases", null, "Transactions", "Risk detection", null,
  "Evidence provenance", "Bilingual evidence", "Review comparison", "Approvals", "Supervisor",
  "Supervisor", "Security", "Policies & evaluations", "AI evaluation lab", null, "AI security testing", null,
];

export default function Capabilities() {
  return <div className="demo-portal">
    <PortalNav current="capabilities" />
    <main className="demo-main">
      <div className="demo-warning"><strong>SYNTHETIC DEMO</strong> · Capability descriptions are a development map; this public site has no connected backend.</div>
      <section className="demo-content">
        <p className="demo-eyebrow">FINAGENT / PRODUCT CAPABILITIES</p>
        <h1>End-to-end capability map</h1>
        <p>Twenty areas in development order. These combine existing functionality in the full application, interface previews and planned work. They are not a production-readiness claim.</p>
        <div className="demo-cards demo-capability-grid">{CAPABILITIES.map((item, index) => <article key={item.title}>
          <span>{String(index + 1).padStart(2, "0")}</span>
          <h2>{item.title}</h2><p>{item.description}</p><p><strong>Remaining:</strong> {item.remaining}</p>
          <details><summary>View capability scope</summary><ul>{CAPABILITY_DETAILS[index]?.map((detail) => <li key={detail}>{detail}</li>)}</ul></details>
          {sampleViews[index] && <p><a href={`/workspace/?view=${encodeURIComponent(sampleViews[index])}`}>Open related sample →</a></p>}
        </article>)}</div>
        <p><a href="/workspace/">Explore the synthetic workspace →</a></p>
      </section>
    </main>
  </div>;
}
