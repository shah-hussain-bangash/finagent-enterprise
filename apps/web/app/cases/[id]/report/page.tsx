import { CasePageHeading } from "@/components/CasePageHeading";
import { EvidenceReference } from "@/components/EvidenceReference";
import { randomUUID } from "node:crypto";
import Link from "next/link";
import { createExport } from "@/app/actions";
import { RecoveryReasonForm } from "@/components/RecoveryReasonForm";
import { ReportActionArea, ReportActionGuard } from "@/components/ReportActionGuard";
import { ReportEditForm } from "@/components/ReportEditForm";
import { SubmitReportForm } from "@/components/SubmitReportForm";
import { FindingTag, type FindingKind } from "@/components/StatusBadge";
import { SubmitButton } from "@/components/SubmitButton";
import { Empty, ErrorState, Flash, Tabs, When } from "@/components/ui";
import { load } from "@/lib/api";
import { requireSession } from "@/lib/session";
import { safeCaseQueue } from "@/lib/case-return";

interface Section { section_id: string; title: string; text: string; claim_ids: string[] }
interface Claim { claim_id: string; section: string; claim_type: FindingKind; text: string; support_status: string; evidence_refs: string[]; citation_refs: string[] }
interface Version {
  report_id: string; report_status: string; current_version_no: number; version_id: string; version_no: number;
  snapshot_id: string; origin: string; author_label: string; edit_note: string | null; created_at: string;
  sections: Section[]; claims: Claim[]; validation: { valid: boolean; problems?: { code: string; section?: string }[] };
  watermark: string | null; diff_from_previous?: { section_id: string; change: string; diff: string[] }[];
}
interface Reports { report: { status: string; current_version_no: number } | null; versions: { version_no: number; origin: string; author_label: string; created_at: string; valid: boolean; edit_note: string | null }[] }

export default async function ReportPage({ params, searchParams }: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const { id } = await params;
  const sp = await searchParams;
  const requestedVersion = typeof sp.v === "string" && /^[1-9]\d{0,8}$/.test(sp.v) ? sp.v : "";
  const queue = safeCaseQueue(sp.queue);
  const reportPath = (version?: string) => {
    const query = new URLSearchParams({ ...(version ? { v: version } : {}), ...(queue ? { queue } : {}) });
    return `/cases/${id}/report${query.size ? `?${query}` : ""}`;
  };
  const returnTo = reportPath(requestedVersion);
  await requireSession(returnTo);
  const uncertainAction = typeof sp.error === "string" && sp.error.startsWith("CONNECTION_ERROR:");
  const list = await load<Reports>(`/api/v1/cases/${id}/reports`, returnTo);
  if (list.error) return <ErrorState error={list.error} what="Report" />;
  const report = list.data.report;
  const requested = sp.v === undefined ? null : /^[1-9]\d{0,8}$/.test(sp.v) ? Number(sp.v) : null;
  const invalidVersion = sp.v !== undefined && (requested === null || !list.data.versions.some((item) => item.version_no === requested));
  const shown = sp.v === undefined ? report?.current_version_no ?? 0 : requested ?? 0;
  const v = report && !invalidVersion ? await load<Version>(`/api/v1/cases/${id}/reports/versions/${shown}`, returnTo) : null;
  const isCurrent = report && shown === report.current_version_no;
  return (
    <ReportActionGuard>
    <section className="case-journey" aria-labelledby="h">
      <CasePageHeading caseId={id} title="Investigation report" description="Review the report, supporting evidence and recorded revisions." queue={queue} />
      <Tabs caseId={id} active="/report" queue={queue} />
      <p><Link href={`/workspace/recorded-review?${new URLSearchParams({ case: id })}`}>Compare recorded report versions →</Link></p>
      <Flash ok={sp.ok} error={sp.error} />
      {uncertainAction && <p className="warn" role="status">Check the recorded report before another action. <a href={`/cases/${id}/report`}>Reload report</a></p>}
      {invalidVersion && <p role="alert">The selected report version was not returned for this case. Choose a version from the revision history.</p>}
      {!report ? <Empty>No draft yet. The draft is produced by the investigation run after evidence and analysis.</Empty> : null}
      {v?.error ? <ErrorState error={v.error} what="Report version" /> : null}
      {v?.data ? (
        <>
          <p>Report status <span className={`badge badge-${report?.status.toLowerCase()}`}>{report?.status}</span> - viewing
            version {v.data.version_no} of {v.data.current_version_no} ({v.data.origin}, {v.data.author_label},{" "}
            <When iso={v.data.created_at} />)</p>
          <p><Link href={`/cases/${id}/evidence/${v.data.snapshot_id}${queue ? `?${new URLSearchParams({ queue })}` : ""}`}>Inspect the evidence snapshot bound to this report version →</Link></p>
          {!isCurrent ? <p className="warn">You are viewing an earlier version. <Link href={reportPath()}>Return to the current report</Link> to manage the current submission.</p> : null}
          {v.data.watermark ? <p className="warn"><strong>{v.data.watermark}</strong></p> : null}
          {!v.data.validation.valid ? (
            <div role="alert" className="flash flash-error">Validation problems (block submission):
              <ul>{v.data.validation.problems?.map((p, i) => <li key={i}>{p.code}{p.section ? ` in ${p.section}` : ""}</li>)}</ul></div>
          ) : <p className="flash flash-ok">Deterministic validation passed.</p>}
          {!uncertainAction && isCurrent && report?.status === "DRAFT" ? (
            <ReportEditForm caseId={id} version={v.data.version_no} sections={v.data.sections} />
          ) : (
            v.data.sections.map((s) => (
              <div key={s.section_id} className="panel"><h2>{s.title}</h2><p style={{ whiteSpace: "pre-wrap" }}>{s.text}</p></div>
            ))
          )}
          <h2>Claims and evidence links</h2>
          <ul>
            {v.data.claims.map((c) => (
              <li key={c.claim_id} className="claim"><FindingTag kind={c.claim_type} /> {c.text}{" "}
                <span className="muted">[{c.support_status}; {[...c.evidence_refs, ...c.citation_refs].length === 0 ? "no references returned" : [...c.evidence_refs, ...c.citation_refs].map((r, index) =>
                  <span key={`${r}-${index}`}>{index > 0 && ", "}<EvidenceReference reference={r} caseId={id} snapshotId={v.data.snapshot_id} queue={queue} /></span>)}]</span></li>
            ))}
          </ul>
          {v.data.diff_from_previous?.length ? (
            <details><summary>Changes from the previous version</summary>
              {v.data.diff_from_previous.map((d) => (
                <div key={d.section_id}><strong>{d.section_id}</strong> ({d.change})<pre className="diff">{d.diff.join("\n")}</pre></div>
              ))}
            </details>
          ) : null}
          <ReportActionArea>
          {!uncertainAction && isCurrent && report?.status === "DRAFT" && v.data.validation.valid ? (
            <SubmitReportForm caseId={id} version={v.data.version_no} requestKey={randomUUID()} />
          ) : null}
          {isCurrent && report?.status === "DRAFT" && !v.data.validation.valid ? <p className="warn">Resolve the validation problems above before submitting this version for review.</p> : null}
          {!uncertainAction && isCurrent && report?.status === "SUBMITTED" ? (
            <RecoveryReasonForm kind="withdraw" recordId={id} />
          ) : null}
          {!uncertainAction && <form action={createExport} className="inline panel">
            <input type="hidden" name="case_id" value={id} />
            <input type="hidden" name="version_no" value={v.data.version_no} />
            <SubmitButton>Export this version</SubmitButton>
            <span className="muted">Reviewers and supervisors only. Unapproved versions carry a DRAFT watermark.</span>
          </form>}
          </ReportActionArea>
        </>
      ) : null}
      {list.data.versions.length ? (
        <>
          <h2>Revision history</h2>
          <div className="report-history-table" role="region" aria-label="Report revision history table" tabIndex={0}><table>
            <caption>Recorded report revisions</caption>
            <thead><tr><th scope="col">Version</th><th scope="col">Origin</th><th scope="col">Author</th><th scope="col">Valid</th><th scope="col">Note</th><th scope="col">Created</th></tr></thead>
            <tbody>
              {list.data.versions.map((h) => (
                <tr key={h.version_no}>
                  <td><Link href={reportPath(String(h.version_no))}>v{h.version_no}</Link></td>
                  <td>{h.origin}</td><td>{h.author_label}</td><td>{h.valid ? "yes" : "no"}</td>
                  <td>{h.edit_note ?? "-"}</td><td><When iso={h.created_at} /></td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </>
      ) : null}
    </section>
    </ReportActionGuard>
  );
}
