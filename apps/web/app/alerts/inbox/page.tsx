import Link from "next/link";
import { CASE_STATUS_LABEL, StatusBadge } from "@/components/StatusBadge";
import { Empty, ErrorState, When } from "@/components/ui";
import { ApiRequestError, listCases, type CaseStatus } from "@/lib/api";
import { requireSession } from "@/lib/session";

export const metadata = { title: "Alert inbox | FinAgent Enterprise" };
const STATUSES: CaseStatus[] = ["RECEIVED", "ASSIGNED", "INVESTIGATING", "BLOCKED", "AWAITING_REVIEW", "REWORK", "APPROVED", "FINALIZING", "COMPLETED", "CANCELLED"];
const PRIORITIES = ["LOW", "NORMAL", "HIGH", "URGENT"];

export default async function AlertInbox({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const { cursor, alert_type: rawType, status: rawStatus, priority: rawPriority, assigned_to_me: rawAssigned } = await searchParams;
  const ambiguousFilters = [cursor, rawType, rawStatus, rawPriority, rawAssigned].some(Array.isArray);
  const enteredType = typeof rawType === "string" ? rawType.trim().toUpperCase() : "";
  const validType = !enteredType || /^[A-Z0-9_]{1,64}$/.test(enteredType);
  const alertType = validType && enteredType ? enteredType : undefined;
  const status = rawStatus && STATUSES.includes(rawStatus as CaseStatus) ? rawStatus as CaseStatus : undefined;
  const validStatus = !rawStatus || Boolean(status);
  const priority = rawPriority && PRIORITIES.includes(rawPriority) ? rawPriority : undefined;
  const validPriority = !rawPriority || Boolean(priority);
  const assignedToMe = rawAssigned === "true";
  const validAssigned = !rawAssigned || assignedToMe;
  const filters = new URLSearchParams({ ...(alertType ? {alert_type: alertType} : {}), ...(status ? {status} : {}), ...(priority ? {priority} : {}), ...(assignedToMe ? {assigned_to_me: "true"} : {}) });
  // Do not preserve a cursor across sign-in; it may no longer describe the same page.
  const returnTo = filters.size ? `/alerts/inbox?${filters}` : "/alerts/inbox";
  await requireSession(returnTo);
  let page: Awaited<ReturnType<typeof listCases>> | null = null;
  let error: ApiRequestError | null = null;
  let filterUnavailable = false;
  try {
    if (!ambiguousFilters && validType && validStatus && validPriority && validAssigned) page = await listCases(status, cursor, returnTo, priority, undefined, assignedToMe || undefined, alertType);
    if (page && ((status && page.applied_filters?.status !== status) || (alertType && page.applied_filters?.alert_type !== alertType) || (priority && page.applied_filters?.priority !== priority) || (assignedToMe && page.applied_filters?.assigned_to_me !== true))) { page = null; filterUnavailable = true; }
  } catch (e) {
    if (!(e instanceof ApiRequestError)) throw e;
    error = e;
  }
  return <section aria-labelledby="alert-inbox-heading">
    <div className="portal-page-heading"><p className="portal-eyebrow">INVESTIGATION / ALERT INBOX</p>
      <h1 id="alert-inbox-heading">Alert inbox</h1>
      <p>Alerts associated with cases available to your account, newest case first.</p>
    </div>
    <p className="panel">This view lists case-linked alerts only. Alerts without an accessible case and intake failures are not shown here.</p>
    <form className="panel case-queue-filter" method="get">
      <label htmlFor="alert-type">Alert type</label>
      <input id="alert-type" name="alert_type" defaultValue={enteredType} maxLength={64} pattern="[A-Za-z0-9_]{1,64}" placeholder="For example TM_STRUCTURING" />
      <label htmlFor="case-status">Case status</label>
      <select id="case-status" name="status" defaultValue={status ?? ""}><option value="">All statuses</option>{STATUSES.map(item => <option key={item} value={item}>{CASE_STATUS_LABEL[item]}</option>)}</select>
      <label htmlFor="case-priority">Case priority</label>
      <select id="case-priority" name="priority" defaultValue={priority ?? ""}><option value="">All priorities</option>{PRIORITIES.map(item => <option key={item} value={item}>{item.charAt(0) + item.slice(1).toLowerCase()}</option>)}</select>
      <label><input type="checkbox" name="assigned_to_me" value="true" defaultChecked={assignedToMe} /> Assigned directly to me</label>
      <span className="case-ref-help">Shows active assignments to your account; delegated assignments are excluded.</span>
      <button type="submit">Filter alerts</button>
      {(enteredType || rawStatus || rawPriority || rawAssigned || ambiguousFilters) && <Link href="/alerts/inbox">Clear filters</Link>}
    </form>
    {ambiguousFilters && <p role="alert">A filter was provided more than once. Clear the filters and choose each value once. No results are shown.</p>}
    {!validType && <p role="alert">Use letters, numbers and underscores for the alert type. No results are shown until the filter is corrected or cleared.</p>}
    {!validStatus && <p role="alert">The selected case status is invalid. No results are shown until the filter is corrected or cleared.</p>}
    {!validPriority && <p role="alert">The selected case priority is invalid. No results are shown until the filter is corrected or cleared.</p>}
    {!validAssigned && <p role="alert">The assignment filter is invalid. No results are shown until the filter is corrected or cleared.</p>}
    {filterUnavailable && <p role="alert">A selected filter is unavailable on the connected service. Clear the filters or update the API.</p>}
    {error && <ErrorState error={error} what="Alert inbox" />}
    {page && page.items.length === 0 && <Empty>{cursor ? "No alerts were returned on this page." : "No case-linked alerts are available in your scope."}</Empty>}
    {page && page.items.length > 0 && <div className="case-queue-table" role="region" aria-label="Case-linked alert table" tabIndex={0}><table>
      <caption>Case-linked alerts in your access scope</caption>
      <thead><tr><th scope="col">Alert reference</th><th scope="col">Type</th><th scope="col">Source</th><th scope="col">Case</th><th scope="col">Case status</th><th scope="col">Case created</th></tr></thead>
      <tbody>{page.items.map(item => <tr key={item.case_id}>
        <td>{item.source_alert_id}</td><td>{item.alert_type}</td><td>{item.source_system}</td>
        <td><Link href={`/cases/${item.case_id}?${new URLSearchParams({ queue: returnTo })}`}>{item.case_id.slice(0, 8)}</Link></td>
        <td><StatusBadge status={item.status} /></td><td><When iso={item.created_at} /></td>
      </tr>)}</tbody>
    </table></div>}
    {page?.next_cursor && <p><Link href={`/alerts/inbox?${new URLSearchParams({ ...Object.fromEntries(filters), cursor: page.next_cursor })}`}>Next page →</Link></p>}
    {cursor && <p><Link href={returnTo}>← First page</Link></p>}
  </section>;
}
