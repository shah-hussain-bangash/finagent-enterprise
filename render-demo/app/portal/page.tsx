export default function Portal() {
 const areas = [
  ["Case queue", "Explore illustrative investigation views in the workspace."],
  ["Evidence and risk", "Review synthetic risk indicators and evidence examples."],
  ["Human review", "See the planned independent review experience."],
  ["Governance", "Explore example evaluation and security oversight."],
 ];
 return <div className="demo-portal">
  <aside className="demo-nav"><strong>FinAgent Enterprise</strong><span>PORTAL PREVIEW</span><a href="/portal/" aria-current="page">Overview</a><a href="/capabilities/">Capabilities</a><a href="/workspace/">Workspace preview →</a><a href="/">Exit demo</a></aside>
  <main className="demo-main"><div className="demo-warning"><strong>SYNTHETIC DEMO</strong> · No authentication, live case data, saved decisions or production actions.</div>
   <header className="demo-portal-hero"><p>FINAGENT ENTERPRISE / INVESTIGATION PORTAL</p><h1>Investigate. Correlate. <span>Review.</span></h1><p>Follow the evidence and explore a financial investigation workspace with human oversight.</p><a href="/workspace/">Open workspace →</a></header>
   <section className="demo-content"><p className="demo-eyebrow">ENTERPRISE PORTAL PREVIEW</p><h2>Investigation capabilities</h2><p>Explore the interface using illustrative examples. Connected operations are not available in this public preview.</p><p><a href="/capabilities/">View all 20 capability areas →</a></p><div className="demo-cards">{areas.map(([title, detail], i) => <article key={title}><span>0{i+1}</span><h3>{title}</h3><p>{detail}</p><a href="/workspace/">Explore workspace →</a></article>)}</div></section>
   <section className="demo-content"><h2>Designed for human oversight</h2><p>All information in this preview is synthetic. Role selection is illustrative and does not provide real access or approval authority.</p><a href="/workspace/">Continue to workspace →</a></section>
  </main>
 </div>;
}
