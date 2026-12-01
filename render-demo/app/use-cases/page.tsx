import PortalNav from "../PortalNav";

const examples = [
  {title: "Investigate a case", detail: "Explore a sample case queue and investigation interface.", href: "/workspace/?view=Cases"},
  {title: "Inspect supporting documents", detail: "Review illustrative document and provenance views.", href: "/workspace/?view=Documents"},
  {title: "Review an investigation", detail: "Explore an example independent-review interface.", href: "/workspace/?view=Approvals"},
  {title: "Monitor operations", detail: "See a sample supervisor and workload view.", href: "/workspace/?view=Supervisor"},
];

export default function UseCases() {
  return <div className="demo-portal"><PortalNav current="use-cases" /><main className="demo-main">
    <div className="demo-warning"><strong>SYNTHETIC DEMO</strong> · All use cases below are illustrative; no case data is saved or sent to a backend.</div>
    <section className="demo-content"><p className="demo-eyebrow">FINAGENT / USE CASES</p><h1>Explore investigation use cases</h1>
      <p>Choose an example to view the corresponding workspace preview. Roles and actions are illustrative.</p>
      <div className="demo-cards">{examples.map((item, i) => <article key={item.title}><span>{String(i + 1).padStart(2, "0")}</span><h2>{item.title}</h2><p>{item.detail}</p><a href={item.href}>Open sample →</a></article>)}</div>
    </section></main></div>;
}
