import { randomUUID } from "node:crypto";
import { CaseAssignmentForm } from "@/components/CaseAssignmentForm";
import { CasePriorityForm } from "@/components/CasePriorityForm";
import { safeCaseReturn } from "@/lib/case-return";
import Link from "next/link";
import { CaseStatusForm } from "@/components/CaseStatusForm";
import { ResumeWorkflowForm } from "@/components/ResumeWorkflowForm";
import { StartInvestigationForm } from "@/components/StartInvestigationForm";
import { CaseNoteForm } from "@/components/CaseNoteForm";
import { CaseNoteSearch } from "@/components/CaseNoteSearch";
import { ReopenCaseForm } from "@/components/ReopenCaseForm";
import { StatusBadge } from "@/components/StatusBadge";
import { Empty, ErrorState, Field, Flash, Tabs, When } from "@/components/ui";
import { type CaseStatus, load } from "@/lib/api";
import { requireSession } from "@/lib/session";
import { caseNotePath } from "@/lib/case-note-path";

export interface CaseDetail {
  case_id: string;
  status: CaseStatus;
  priority: string;
  queue: string;
  alert_type: string;
  source_alert_id: string;
  source_system: string;
  classification: string;
  created_at: string;
  updated_at: string;
  status_changed_at: string;
  due_at: string | null;
  record_version: number;
  can_reopen: boolean;
  can_add_notes?: boolean;
  notes_require_mfa?: boolean;
  can_reassign?: boolean;
  reassignment_requires_mfa?: boolean;
  can_change_block_status?: boolean;
  block_status_requires_mfa?: boolean;
  reopening_requires_mfa: boolean;
  blocked_reason: string | null;
  blocked_owner_role: string | null;
  assigned_analyst_id: string | null;
  assigned_reviewer_id: string | null;
  alert: { subject_refs: string[]; window_start: string; window_end: string; severity: string | null; occurred_at: string };
  timeline: { from: string | null; to: string; actor: string; reason: string; at: string }[];
}

export interface RunView {
  run_id: string;
  status: string;
  status_reason: string;
  workflow_type: string;
  next_action: string | null;
  blockers: { code: string; reason?: string; operation_id?: string }[];
  created_at: string;
  attempt: number;
}

export default async function CaseOverview({ params, searchParams }: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const { id } = await params;
  const sp = await searchParams;
  const before = typeof sp.notes_before === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(sp.notes_before) ? sp.notes_before : null;
  const focus = typeof sp.notes_focus === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(sp.notes_focus) ? sp.notes_focus : null;
  const requestedQueue = safeCaseReturn(sp.queue);
  const isInbox = requestedQueue === "/alerts/inbox" || requestedQueue?.startsWith("/alerts/inbox?");
  const queueHref = requestedQueue === "/cases" || requestedQueue?.startsWith("/cases?") || isInbox ? requestedQueue! : "/cases";
  const context = requestedQueue && (isInbox || requestedQueue === "/cases" || requestedQueue.startsWith("/cases?")) ? queueHref : null;
  const returnPath = caseNotePath(id, context, focus ? { key: "notes_focus", id: focus } : before ? { key: "notes_before", id: before } : undefined);
  await requireSession(returnPath);
  const conflict = typeof sp.error === "string" && sp.error.startsWith("VERSION_CONFLICT:");
  const uncertainAction = conflict || (typeof sp.error === "string" && sp.error.startsWith("CONNECTION_ERROR:"));
  const { data: c, error } = await load<CaseDetail>(`/api/v1/cases/${id}`, returnPath);
  if (error) return <ErrorState error={error} what="Case" />;
  const runs = await load<{ items: RunView[] }>(`/api/v1/cases/${id}/workflows`, returnPath);
  const notesQuery = focus ? `?at=${focus}` : before ? `?before=${before}` : "";
  const notes = await load<{ items: { note_id: string; author_id: string; body: string | null; created_at: string; follow_up_to: string | null }[]; has_more: boolean; next_before: string | null }>(`/api/v1/cases/${id}/notes${notesQuery}`, returnPath);
  const active = runs.data?.items.find((r) => !["SUCCEEDED", "FAILED", "CANCELLED"].includes(r.status));
  return (
    <section className="case-journey" aria-labelledby="h">
      <header className="case-page-heading">
        <p className="portal-eyebrow">INVESTIGATION / CASE OVERVIEW</p>
        <h1 id="h">Case {c.case_id.slice(0, 8)} <StatusBadge status={c.status} /></h1>
        <p>Review the case details, investigation runs and recorded activity.</p>
        <div className="case-heading-links"><Link href={queueHref}>← Back to {isInbox ? "alert inbox" : "case queue"}</Link><Link href={`/workspace/case-overview?${new URLSearchParams({ case: c.case_id })}`}>Open connected investigation overview →</Link></div>
      </header>
      <Tabs caseId={id} active="" queue={requestedQueue} />
      <Flash ok={sp.ok} error={sp.error} />
      {uncertainAction && <p className="warn" role="status">{conflict ? "The case changed while you were working. Review the latest case before another action." : "Check the recorded case before another action."} <a href={`/cases/${id}?${new URLSearchParams({queue: queueHref})}`}>Reload case</a></p>}
      {c.status === "BLOCKED" ? (
        <p className="warn" role="status"><strong>Blocked:</strong> {c.blocked_reason} (owner: {c.blocked_owner_role})</p>
      ) : null}
      <div className="panel">
        <dl className="facts">
          <Field label="Alert">{c.alert_type} - {c.source_alert_id} ({c.source_system})</Field>
          <Field label="Severity">{c.alert.severity ?? "-"}</Field>
          <Field label="Subjects">{c.alert.subject_refs.join(", ")}</Field>
          <Field label="Activity window"><When iso={c.alert.window_start} /> to <When iso={c.alert.window_end} /></Field>
          <Field label="Priority">{c.priority}</Field>
          <Field label="Classification">{c.classification}</Field>
          <Field label="Analyst">{c.assigned_analyst_id ?? "unassigned"}</Field>
          <Field label="Reviewer">{c.assigned_reviewer_id ?? "not yet assigned"}</Field>
          <Field label="Due (escalation)"><When iso={c.due_at} /></Field>
          <Field label="Record version">{c.record_version}</Field>
        </dl>
      </div>

      {!uncertainAction && c.can_reassign && (c.reassignment_requires_mfa
        ? <p className="warn">Changing assignments or priority requires additional authentication. <Link href="/security">Open account security</Link></p>
        : <div className="case-supervisor-controls"><CaseAssignmentForm caseId={id} recordVersion={c.record_version} analystId={c.assigned_analyst_id} reviewerId={c.assigned_reviewer_id} queueHref={queueHref} /><CasePriorityForm caseId={id} recordVersion={c.record_version} priority={c.priority} queueHref={queueHref} /></div>)}

      <h2>Investigation runs</h2>
      {runs.error ? <ErrorState error={runs.error} what="Runs" /> : null}
      {runs.data && runs.data.items.length === 0 ? <Empty>No investigation has been started.</Empty> : null}
      {runs.data && runs.data.items.length > 0 ? (
        <div className="case-run-table" role="region" aria-label="Investigation runs table" tabIndex={0}><table>
          <caption>Recorded investigation runs</caption>
          <thead><tr><th scope="col">Run</th><th scope="col">Status</th><th scope="col">Reason / next action</th><th scope="col">Started</th></tr></thead>
          <tbody>
            {runs.data.items.map((r) => (
              <tr key={r.run_id}>
                <td><Link href={`/workflows/${r.run_id}`}>{r.run_id.slice(0, 8)}</Link> ({r.workflow_type})</td>
                <td><span className={`badge badge-${r.status.toLowerCase()}`}>{r.status}</span></td>
                <td>{r.status_reason}{r.next_action ? <div className="muted">{r.next_action}</div> : null}</td>
                <td><When iso={r.created_at} /></td>
              </tr>
            ))}
          </tbody>
        </table></div>
      ) : null}
      {!uncertainAction && runs.data && !active && ["ASSIGNED", "INVESTIGATING", "REWORK"].includes(c.status) ? (
        <StartInvestigationForm caseId={id} requestKey={randomUUID()} />
      ) : null}
      {!uncertainAction && active?.status === "WAITING_EVIDENCE" ? (
        <ResumeWorkflowForm runId={active.run_id} action="EVIDENCE_SUPPLIED" returnPath={`/cases/${id}`} label="What changed (required)" button="Evidence supplied - continue" />
      ) : null}
      {!uncertainAction && active?.status === "WAITING_REVIEW" && ["INVESTIGATING", "REWORK"].includes(c.status) ? (
        <ResumeWorkflowForm runId={active.run_id} action="REANALYZE" returnPath={`/cases/${id}`} label="Re-analyse with fresh evidence (reason)" button="Re-run evidence and analysis" />
      ) : null}
      {!uncertainAction && c.can_change_block_status && (c.block_status_requires_mfa
        ? <p className="warn">Additional authentication is required to change the case block status. <Link href="/security">Open account security</Link></p>
        : <CaseStatusForm caseId={id} recordVersion={c.record_version} blocked={c.status === "BLOCKED"} queueHref={queueHref} />)}
      {!uncertainAction && ["INVESTIGATING", "BLOCKED"].includes(c.status) && c.can_change_block_status === undefined && <p className="muted">Case status controls are unavailable until the connected service provides access information.</p>}

      {!uncertainAction && c.status === "COMPLETED" && c.can_reopen ? (
        <div className="panel" aria-labelledby="reopen-heading">
          <h2 id="reopen-heading">Reopen completed case</h2>
          <p id="reopen-help">
            Previous completion and approval records remain in the case history. Reopening creates a new
            draft that needs independent review. The assigned analyst can then start a new investigation.
          </p>
          {c.reopening_requires_mfa ? (
            <p className="warn" role="status">
              Multi-factor authentication is required to reopen this case. <Link href="/signin">Sign in with MFA</Link>.
            </p>
          ) : runs.error ? (
            <p className="warn">Investigation status could not be checked. Reload the page before reopening.</p>
          ) : active ? (
            <p className="warn">An investigation is still active or unresolved. Resolve it before reopening.</p>
          ) : (
            <ReopenCaseForm caseId={id} recordVersion={c.record_version} />
          )}
        </div>
      ) : null}

      <h2 id="case-notes">Case notes</h2>
      {notes.data && <CaseNoteSearch caseId={id} queue={context} />}
      {notes.error && <ErrorState error={notes.error} what="Case notes" />}
      {((sp.notes_before && !before) || (sp.notes_focus && !focus)) && <p role="alert">The notes page reference is invalid; showing the available notes.</p>}
      {notes.data && <>{notes.data.items.length === 0 ? <Empty>{before ? "No older notes were returned." : "No case notes have been recorded."}</Empty> : <ol>{notes.data.items.map((note) => <li key={note.note_id} id={`note-${note.note_id}`}><p style={{whiteSpace: "pre-wrap"}}>{note.body ?? "Note content is unavailable."}</p><small>Note {note.note_id.slice(0, 8)} · Author {note.author_id} · <When iso={note.created_at} />{note.follow_up_to && <> · <Link href={`${caseNotePath(id, context, { key: "notes_focus", id: note.follow_up_to })}#note-${note.follow_up_to}`}>Open original note {note.follow_up_to.slice(0, 8)}</Link></>}</small></li>)}</ol>}{notes.data.has_more && notes.data.next_before && <p><Link href={`${caseNotePath(id, context, { key: "notes_before", id: notes.data.next_before })}#case-notes`}>Older notes →</Link></p>}{(before || focus) && <p><Link href={`${caseNotePath(id, context)}#case-notes`}>← Latest notes</Link></p>}</>}
      {notes.data && c.can_add_notes && !uncertainAction && <CaseNoteForm caseId={id} noteId={randomUUID()} previousNotes={notes.data.items} queue={context} />}
      {notes.data && c.notes_require_mfa && <p className="warn">Additional authentication is required to add a note. <Link href="/security">Open account security</Link></p>}

      <h2>Status timeline</h2>
      <ol>
        {c.timeline.map((t, i) => (
          <li key={i}><When iso={t.at} /> - {t.from ?? "new"} to <strong>{t.to}</strong> by {t.actor}: {t.reason}</li>
        ))}
      </ol>
    </section>
  );
}
