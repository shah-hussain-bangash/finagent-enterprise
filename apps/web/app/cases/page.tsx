import Link from "next/link";
import { CASE_STATUS_LABEL, StatusBadge } from "@/components/StatusBadge";
import { Empty, ErrorState, When } from "@/components/ui";
import { ApiRequestError, type CaseStatus, listCases } from "@/lib/api";
import { requireSession } from "@/lib/session";

const STATUSES: CaseStatus[] = ["RECEIVED", "ASSIGNED", "INVESTIGATING", "BLOCKED", "AWAITING_REVIEW", "REWORK",
  "APPROVED", "FINALIZING", "COMPLETED", "CANCELLED"];
const PRIORITIES = ["LOW", "NORMAL", "HIGH", "URGENT"];

export default async function Cases({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const ambiguousFilters = [sp.status, sp.priority, sp.case_ref, sp.alert_ref, sp.assigned_to_me, sp.cursor].some(Array.isArray);
  const status = STATUSES.includes(sp.status as CaseStatus) ? (sp.status as CaseStatus) : undefined;
  const priority = sp.priority && PRIORITIES.includes(sp.priority) ? sp.priority : undefined;
  const caseRefInput = typeof sp.case_ref === "string" ? sp.case_ref.trim() : "";
  const caseRef = /^[0-9a-f]{8}$/i.test(caseRefInput) ? caseRefInput.toLowerCase() : undefined;
  const alertRefInput = typeof sp.alert_ref === "string" ? sp.alert_ref.trim() : "";
  const alertRef = /^[A-Za-z0-9._:/-]{1,200}$/.test(alertRefInput) ? alertRefInput : undefined;
  const assignedToMe = sp.assigned_to_me === "true";
  const invalidFilters = Boolean(ambiguousFilters || (sp.status && !status) || (sp.priority && !priority) || (caseRefInput && !caseRef) || (alertRefInput && !alertRef) || (sp.assigned_to_me && !assignedToMe));
  const returnQuery = new URLSearchParams({ ...(status ? { status } : {}), ...(priority ? { priority } : {}), ...(caseRef ? { case_ref: caseRef } : {}), ...(alertRef ? { alert_ref: alertRef } : {}), ...(assignedToMe ? { assigned_to_me: "true" } : {}) });
  // Cursors are intentionally omitted: a restored queue starts at the first page.
  const returnTo = `/cases${returnQuery.size ? `?${returnQuery}` : ""}`;
  await requireSession(returnTo);
  let page: Awaited<ReturnType<typeof listCases>> | null = null;
  let error: ApiRequestError | null = null;
  let filterUnavailable = false;
  if (!invalidFilters) {
    try {
      page = alertRef
        ? await listCases(status, sp.cursor, returnTo, priority, caseRef, assignedToMe || undefined, undefined, alertRef)
        : await listCases(status, sp.cursor, returnTo, priority, caseRef, assignedToMe || undefined);
      if ((status && page.applied_filters?.status !== status) || (priority && page.applied_filters?.priority !== priority) || (caseRef && page.applied_filters?.case_ref !== caseRef) || (alertRef && page.applied_filters?.alert_ref !== alertRef) || (assignedToMe && page.applied_filters?.assigned_to_me !== true)) {
        filterUnavailable = true;
        page = null;
      }
    } catch (e) {
      if (!(e instanceof ApiRequestError)) throw e;
      error = e;
    }
  }
  return (
    <section aria-labelledby="h">
      <div className="portal-page-heading"><p className="portal-eyebrow">INVESTIGATION / WORKLOAD</p>
        <h1 id="h">Case queue</h1>
        <p>Review cases available to your account. Open a case to inspect its investigation and evidence.</p>
      </div>
      <form className="panel case-queue-filter" method="get">
        <label htmlFor="case_ref">Case ID</label>
        <input id="case_ref" name="case_ref" defaultValue={caseRefInput} maxLength={8} pattern="[0-9a-fA-F]{8}" placeholder="First 8 characters" aria-describedby="case-ref-help" />
        <span id="case-ref-help" className="case-ref-help">Enter the first eight characters of a case ID.</span>
        <label htmlFor="alert_ref">Alert reference</label>
        <input id="alert_ref" name="alert_ref" defaultValue={alertRefInput} maxLength={200} pattern="[A-Za-z0-9._:/-]{1,200}" aria-describedby="alert-ref-help" />
        <span id="alert-ref-help" className="case-ref-help">Exact, case-sensitive reference from the alert source.</span>
        <label htmlFor="status">Status</label>
        <select id="status" name="status" defaultValue={status ?? ""}>
          <option value="">All</option>
          {STATUSES.map((s) => <option key={s} value={s}>{CASE_STATUS_LABEL[s]}</option>)}
        </select>
        <label htmlFor="priority">Priority</label>
        <select id="priority" name="priority" defaultValue={priority ?? ""}>
          <option value="">All priorities</option>
          {PRIORITIES.map((p) => <option key={p} value={p}>{p.charAt(0) + p.slice(1).toLowerCase()}</option>)}
        </select>
        <label><input type="checkbox" name="assigned_to_me" value="true" defaultChecked={assignedToMe} /> Assigned directly to me</label>
        <span className="case-ref-help">Shows active assignments to your account; delegated assignments are excluded.</span>
        <button type="submit">Filter</button>
        {(sp.status || sp.priority || caseRefInput || alertRefInput || sp.assigned_to_me || ambiguousFilters) && <Link href="/cases">Clear filters</Link>}
      </form>
      {ambiguousFilters && <p role="alert">A filter was provided more than once. Clear the filters and choose each value once. No results are shown.</p>}
      {sp.status && !status && <p role="alert">The requested status was not recognized. Choose a status or clear the filters.</p>}
      {sp.priority && !priority && <p role="alert">The requested priority was not recognized. Choose a priority or clear the filters.</p>}
      {sp.assigned_to_me && !assignedToMe && <p role="alert">The assignment filter was not recognized. Clear the filters and try again.</p>}
      {caseRefInput && !caseRef && <p role="alert">Enter the first eight characters of the case ID using numbers 0–9 and letters A–F. No results are shown until the ID is corrected or cleared.</p>}
      {alertRefInput && !alertRef && <p role="alert">The alert reference is invalid. Use letters, numbers, periods, underscores, colons, slashes or hyphens.</p>}
      {filterUnavailable && <p className="warn" role="alert">The selected filter is unavailable on the connected service. Clear the filters to view the case queue.</p>}
      {error ? <ErrorState error={error} what="Cases" /> : null}
      {page && page.items.length === 0 ? <Empty>{sp.cursor ? "No cases were returned on this page. Return to the first page to check the queue." : "No cases were returned for this filter."}</Empty> : null}
      {page && page.items.length > 0 ? (
        <div className="case-queue-table" role="region" aria-label="Case queue table" tabIndex={0}><table>
          <caption>Cases you are permitted to see (newest first)</caption>
          <thead>
            <tr><th scope="col">Case</th><th scope="col">Status</th><th scope="col">Priority</th><th scope="col">Alert</th><th scope="col">Created</th><th scope="col">Updated</th></tr>
          </thead>
          <tbody>
            {page.items.map((c) => (
              <tr key={c.case_id}>
                <td><a href={`/cases/${c.case_id}?${new URLSearchParams({ queue: returnTo })}`}>{c.case_id.slice(0, 8)}</a></td>
                <td><StatusBadge status={c.status} /></td>
                <td>{c.priority}</td>
                <td>{c.alert_type} - {c.source_alert_id}</td>
                <td><When iso={c.created_at} /></td>
                <td><When iso={c.updated_at} /></td>
              </tr>
            ))}
          </tbody>
        </table></div>
      ) : null}
      {page?.next_cursor ? (
        <p><Link href={`/cases?${new URLSearchParams({ ...Object.fromEntries(returnQuery), cursor: page.next_cursor })}`}>Next page</Link></p>
      ) : null}
      {sp.cursor && <p><Link href={returnTo}>← First page</Link></p>}
    </section>
  );
}
