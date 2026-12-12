// Only restore canonical case pages, validated queue filters, or explicitly supported workspace selections.
const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const CASE_PATH = new RegExp(`^/cases/${UUID}(?:/(?:evidence|documents|report|agents|audit))?$`, "i");
const CASE_QUEUE_CONTEXT_BASE = new RegExp(`^/cases/${UUID}(?:/(?:evidence|audit|agents))?$`, "i");
const CASE_OVERVIEW_BASE = new RegExp(`^/cases/${UUID}$`, "i");
const CASE_NOTES_PATH = new RegExp(`^/cases/${UUID}\\?notes_(?:focus|before)=${UUID}$`, "i");
const REPORT_VERSION_PATH = new RegExp(`^/cases/${UUID}/report\\?v=[1-9][0-9]{0,8}$`, "i");
const REPORT_BASE = new RegExp(`^/cases/${UUID}/report$`, "i");
const CURRENT_EVIDENCE_PATH = new RegExp(`^/cases/${UUID}/evidence\\?item=${UUID}$`, "i");
const SNAPSHOT_PATH = new RegExp(`^/cases/${UUID}/evidence/${UUID}(?:\\?item=${UUID})?$`, "i");
const EVIDENCE_BASE = new RegExp(`^/cases/${UUID}/evidence(?:/${UUID})?$`, "i");
const ITEM_ID = new RegExp(`^${UUID}$`, "i");
const DOCUMENT_BASE = new RegExp(`^/documents/${UUID}$`, "i");
const CASE_DOCUMENTS_BASE = new RegExp(`^/cases/${UUID}/documents$`, "i");
const SEGMENTS_PATH = new RegExp(`^/documents/${UUID}/versions/${UUID}/segments(?:\\?offset=(?:0|[1-9][0-9]{0,6}))?$`, "i");
const WORKSPACE_PATH = new RegExp(`^/workspace/(?:case-overview|customer-intelligence|evidence-briefing|recorded-transactions|recorded-sanctions|recorded-risk|recorded-review|recorded-provenance|recorded-monitor|snapshot-selection)\\?case=${UUID}$`, "i");
const SELECTED_PATH = new RegExp(`^/workspace/(?:recorded-provenance\\?case=${UUID}&document=${UUID}|recorded-monitor\\?case=${UUID}&run=${UUID}|snapshot-selection\\?case=${UUID}&output=${UUID}|recorded-review\\?case=${UUID}&version=[1-9][0-9]{0,8})$`, "i");
const PROVENANCE_PAGE_PATH = new RegExp(`^/workspace/recorded-provenance\\?case=${UUID}(?:&document=${UUID})?&doc_offset=(?:0|[1-9][0-9]{0,5}|1000000)$`, "i");
const QUEUE_STATUSES = new Set(["RECEIVED", "ASSIGNED", "INVESTIGATING", "BLOCKED", "AWAITING_REVIEW", "REWORK", "APPROVED", "FINALIZING", "COMPLETED", "CANCELLED"]);
const QUEUE_PRIORITIES = new Set(["LOW", "NORMAL", "HIGH", "URGENT"]);
const DOCUMENT_STATUSES = new Set(["RECEIVED", "QUARANTINED", "STORED", "PARSING", "PARSED", "OCR_UNAVAILABLE", "PARSE_FAILED"]);

function safeDocumentListReturn(value: string): string | null {
  if (value.length > 1800) return null;
  if (CASE_DOCUMENTS_BASE.test(value)) return value;
  const split = value.split("?");
  if (split.length !== 2 || !CASE_DOCUMENTS_BASE.test(split[0]!)) return null;
  const query = new URLSearchParams(split[1]);
  const keys = [...query.keys()];
  if (!keys.length || keys.some((key) => !["offset", "status", "document_type", "queue"].includes(key) || query.getAll(key).length !== 1)) return null;
  const offset = query.get("offset"), status = query.get("status"), type = query.get("document_type");
  const queueValue = query.get("queue"), queue = queueValue === null ? null : safeCaseQueue(queueValue);
  if ((offset !== null && !/^(0|[1-9][0-9]{0,5}|1000000)$/.test(offset))
    || (status !== null && !DOCUMENT_STATUSES.has(status))
    || (type !== null && !/^[A-Z0-9_]{1,48}$/.test(type))
    || (queueValue !== null && !queue)) return null;
  const safe = new URLSearchParams();
  if (status) safe.set("status", status);
  if (type) safe.set("document_type", type);
  if (offset && offset !== "0") safe.set("offset", offset);
  if (queue) safe.set("queue", queue);
  return safe.size ? `${split[0]}?${safe}` : split[0]!;
}

function safeDocumentReviewReturn(value: string): string | null {
  if (value.length > 3600) return null;
  const split = value.split("?");
  if (split.length > 2 || !DOCUMENT_BASE.test(split[0]!)) return null;
  if (split.length === 1) return value;
  const query = new URLSearchParams(split[1]);
  const keys = [...query.keys()];
  if (!keys.length || keys.some((key) => !["fields_page", "returnTo"].includes(key) || query.getAll(key).length !== 1)) return null;
  const page = query.get("fields_page"), back = query.get("returnTo");
  const safeBack = back ? safeDocumentListReturn(back) : null;
  if ((page !== null && !/^[1-9][0-9]{0,5}$/.test(page)) || (back !== null && !safeBack)) return null;
  const safe = new URLSearchParams();
  if (page && page !== "1") safe.set("fields_page", page);
  if (safeBack) safe.set("returnTo", safeBack);
  return safe.size ? `${split[0]}?${safe}` : split[0]!;
}

function safeQueueReturn(value: string): string | null {
  if (value === "/cases") return value;
  if (value.length > 900 || !value.startsWith("/cases?")) return null;
  const query = new URLSearchParams(value.slice("/cases?".length));
  const keys = [...query.keys()];
  if (!keys.length || keys.some(key => !["status", "priority", "case_ref", "alert_ref", "assigned_to_me"].includes(key) || query.getAll(key).length !== 1)) return null;
  const status = query.get("status"), priority = query.get("priority"), caseRef = query.get("case_ref");
  const assigned = query.get("assigned_to_me");
  const alertRef = query.get("alert_ref");
  if ((status !== null && !QUEUE_STATUSES.has(status)) || (priority !== null && !QUEUE_PRIORITIES.has(priority)) || (caseRef !== null && !/^[0-9a-f]{8}$/i.test(caseRef)) || (alertRef !== null && !/^[A-Za-z0-9._:/-]{1,200}$/.test(alertRef)) || (assigned !== null && assigned !== "true")) return null;
  const safe = new URLSearchParams();
  if (status) safe.set("status", status);
  if (priority) safe.set("priority", priority);
  if (caseRef) safe.set("case_ref", caseRef.toLowerCase());
  if (alertRef) safe.set("alert_ref", alertRef);
  if (assigned) safe.set("assigned_to_me", assigned);
  return `/cases?${safe}`;
}

function safeAlertInboxReturn(value: string): string | null {
  if (value === "/alerts/inbox") return value;
  if (value.length > 256 || !value.startsWith("/alerts/inbox?")) return null;
  const query = new URLSearchParams(value.slice("/alerts/inbox?".length));
  const keys = [...query.keys()];
  if (!keys.length || keys.some(key => !["alert_type", "status", "priority", "assigned_to_me"].includes(key) || query.getAll(key).length !== 1)) return null;
  const type = query.get("alert_type");
  const status = query.get("status");
  const priority = query.get("priority");
  const assigned = query.get("assigned_to_me");
  if ((type !== null && !/^[A-Z0-9_]{1,64}$/.test(type)) || (status !== null && !QUEUE_STATUSES.has(status)) || (priority !== null && !QUEUE_PRIORITIES.has(priority)) || (assigned !== null && assigned !== "true")) return null;
  const safe = new URLSearchParams();
  if (type) safe.set("alert_type", type);
  if (status) safe.set("status", status);
  if (priority) safe.set("priority", priority);
  if (assigned) safe.set("assigned_to_me", assigned);
  return `/alerts/inbox?${safe}`;
}

export function safeCaseQueue(value: unknown): string | null {
  if (typeof value !== "string" || value !== value.trim()) return null;
  return safeQueueReturn(value) ?? safeAlertInboxReturn(value);
}

function safeCaseOverviewQueueReturn(value: string): string | null {
  if (value.length > 1800) return null;
  const parts = value.split("?");
  if (parts.length !== 2 || !CASE_QUEUE_CONTEXT_BASE.test(parts[0]!)) return null;
  const query = new URLSearchParams(parts[1]);
  const keys = [...query.keys()];
  if (query.getAll("queue").length !== 1 || keys.some(key => !["queue", "notes_focus", "notes_before"].includes(key) || query.getAll(key).length !== 1)) return null;
  const focus = query.get("notes_focus"), before = query.get("notes_before");
  if ((focus && (!CASE_OVERVIEW_BASE.test(parts[0]!) || !ITEM_ID.test(focus))) || (before && (!CASE_OVERVIEW_BASE.test(parts[0]!) || !ITEM_ID.test(before))) || (focus && before) || (focus === "") || (before === "")) return null;
  const queue = query.get("queue")!;
  const safeQueue = safeCaseQueue(queue);
  return safeQueue ? `${parts[0]}?${new URLSearchParams({ ...(focus ? { notes_focus: focus } : {}), ...(before ? { notes_before: before } : {}), queue: safeQueue })}` : null;
}

function safeReportQueueReturn(value: string): string | null {
  if (value.length > 1800) return null;
  const parts = value.split("?");
  if (parts.length !== 2 || !REPORT_BASE.test(parts[0]!)) return null;
  const query = new URLSearchParams(parts[1]);
  const keys = [...query.keys()];
  if (!keys.includes("queue") || keys.some(key => !["queue", "v"].includes(key) || query.getAll(key).length !== 1)) return null;
  const queue = safeCaseQueue(query.get("queue"));
  const version = query.get("v");
  if (!queue || (version !== null && !/^[1-9][0-9]{0,8}$/.test(version))) return null;
  const safe = new URLSearchParams({ ...(version ? { v: version } : {}), queue });
  return `${parts[0]}?${safe}`;
}

function safeEvidenceQueueReturn(value: string): string | null {
  if (value.length > 1800) return null;
  const parts = value.split("?");
  if (parts.length !== 2 || !EVIDENCE_BASE.test(parts[0]!)) return null;
  const query = new URLSearchParams(parts[1]);
  const keys = [...query.keys()];
  if (!keys.includes("queue") || keys.some(key => !["queue", "item"].includes(key) || query.getAll(key).length !== 1)) return null;
  const queue = safeCaseQueue(query.get("queue"));
  const item = query.get("item");
  if (!queue || (item !== null && !ITEM_ID.test(item))) return null;
  const safe = new URLSearchParams({ ...(item ? { item: item.toLowerCase() } : {}), queue });
  return `${parts[0]}?${safe}`;
}

export function safeCaseReturn(value: unknown): string | null {
  if (typeof value !== "string" || value !== value.trim()) return null;
  const queue = safeQueueReturn(value);
  if (queue) return queue;
  const inbox = safeAlertInboxReturn(value);
  if (inbox) return inbox;
  const caseQueue = safeCaseOverviewQueueReturn(value);
  if (caseQueue) return caseQueue;
  const reportQueue = safeReportQueueReturn(value);
  if (reportQueue) return reportQueue;
  const evidenceQueue = safeEvidenceQueueReturn(value);
  if (evidenceQueue) return evidenceQueue;
  const documents = safeDocumentListReturn(value);
  if (documents) return documents;
  const document = safeDocumentReviewReturn(value);
  if (document) return document;
  return (CASE_PATH.test(value) || CASE_NOTES_PATH.test(value) || REPORT_VERSION_PATH.test(value) || CURRENT_EVIDENCE_PATH.test(value) || SNAPSHOT_PATH.test(value) || SEGMENTS_PATH.test(value) || WORKSPACE_PATH.test(value) || SELECTED_PATH.test(value) || PROVENANCE_PAGE_PATH.test(value))
    ? value
    : null;
}
