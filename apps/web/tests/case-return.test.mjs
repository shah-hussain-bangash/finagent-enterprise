import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

const source = readFileSync(new URL("../lib/case-return.ts", import.meta.url), "utf8");
const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
const exports = {};
new Function("exports", code)(exports);
const { safeCaseReturn } = exports;
const id = "bf69eaa7-86f5-428f-8e1d-bfa2c57420fd";

test("case return accepts only canonical case screens", () => {
  for (const suffix of ["", "/evidence", "/documents", "/report", "/agents", "/audit"]) {
    assert.equal(safeCaseReturn(`/cases/${id}${suffix}`), `/cases/${id}${suffix}`);
  }
});

test("case note returns preserve one valid note position without external destinations", () => {
  for (const key of ["notes_focus", "notes_before"]) {
    const path = `/cases/${id}?${key}=${id}`;
    assert.equal(safeCaseReturn(path), path);
    assert.equal(safeCaseReturn(`${path}&next=//evil.example`), null);
    assert.equal(safeCaseReturn(`/cases/${id}?${key}=invalid`), null);
    assert.equal(safeCaseReturn(`${path}&${key}=${id}`), null);
  }
});

test("case return accepts only known workspace views with a single case", () => {
  for (const page of ["case-overview", "customer-intelligence", "evidence-briefing", "recorded-transactions", "recorded-sanctions", "recorded-risk",
    "recorded-review", "recorded-provenance", "recorded-monitor", "snapshot-selection"]) {
    const path = `/workspace/${page}?case=${id}`;
    assert.equal(safeCaseReturn(path), path);
    assert.equal(safeCaseReturn(`${path}&next=//evil.example`), null);
  }
  assert.equal(safeCaseReturn(`/workspace/unknown?case=${id}`), null);
});

test("queue and inbox returns preserve only validated filters", () => {
  assert.equal(safeCaseReturn("/cases?alert_ref=SRC%3A123%2F456"), "/cases?alert_ref=SRC%3A123%2F456");
  assert.equal(safeCaseReturn("/cases?alert_ref=bad+reference"), null);
  assert.equal(safeCaseReturn("/cases?alert_ref=one&alert_ref=two"), null);
  const longQueue = `/cases?${new URLSearchParams({ alert_ref: "/".repeat(200) })}`;
  const longDocumentList = `/cases/${id}/documents?${new URLSearchParams({ queue: longQueue })}`;
  const longDocument = `/documents/${id}?${new URLSearchParams({ returnTo: longDocumentList })}`;
  assert.equal(safeCaseReturn(longQueue), longQueue);
  assert.equal(safeCaseReturn(longDocumentList), longDocumentList);
  assert.equal(safeCaseReturn(longDocument), longDocument);
  assert.equal(safeCaseReturn("/cases?status=ASSIGNED&assigned_to_me=true"), "/cases?status=ASSIGNED&assigned_to_me=true");
  assert.equal(safeCaseReturn("/cases?assigned_to_me=false"), null);
  assert.equal(safeCaseReturn("/cases?assigned_to_me=true&assigned_to_me=true"), null);
  assert.equal(safeCaseReturn("/alerts/inbox"), "/alerts/inbox");
  assert.equal(safeCaseReturn("/alerts/inbox?alert_type=TM_STRUCTURING"), "/alerts/inbox?alert_type=TM_STRUCTURING");
  assert.equal(safeCaseReturn("/alerts/inbox?alert_type=TM_STRUCTURING&status=ASSIGNED"), "/alerts/inbox?alert_type=TM_STRUCTURING&status=ASSIGNED");
  assert.equal(safeCaseReturn("/alerts/inbox?status=INVALID"), null);
  assert.equal(safeCaseReturn("/alerts/inbox?alert_type=TM_STRUCTURING&status=ASSIGNED&priority=HIGH"), "/alerts/inbox?alert_type=TM_STRUCTURING&status=ASSIGNED&priority=HIGH");
  assert.equal(safeCaseReturn("/alerts/inbox?priority=INVALID"), null);
  assert.equal(safeCaseReturn("/alerts/inbox?status=ASSIGNED&assigned_to_me=true"), "/alerts/inbox?status=ASSIGNED&assigned_to_me=true");
  assert.equal(safeCaseReturn("/alerts/inbox?assigned_to_me=false"), null);
  assert.equal(safeCaseReturn("/alerts/inbox?assigned_to_me=true&assigned_to_me=true"), null);
  const maxType = "A".repeat(64);
  const fullInbox = `/alerts/inbox?alert_type=${maxType}&status=AWAITING_REVIEW&priority=URGENT&assigned_to_me=true`;
  assert.equal(safeCaseReturn(fullInbox), fullInbox);
  for (const suffix of ["alert_type=BAD%21", "alert_type=ONE&alert_type=TWO", "alert_type=ONE&next=//evil.example", "cursor=opaque"]) {
    assert.equal(safeCaseReturn(`/alerts/inbox?${suffix}`), null);
  }
});

test("case overview restores only a validated queue or alert inbox after sign-in", () => {
  for (const queue of ["/alerts/inbox?alert_type=TM_STRUCTURING&status=ASSIGNED", "/cases?priority=HIGH"]) {
    const path = `/cases/${id}?${new URLSearchParams({ queue })}`;
    assert.equal(safeCaseReturn(path), path);
    const evidence = `/cases/${id}/evidence?${new URLSearchParams({ queue })}`;
    assert.equal(safeCaseReturn(evidence), evidence);
    const audit = `/cases/${id}/audit?${new URLSearchParams({ queue })}`;
    assert.equal(safeCaseReturn(audit), audit);
    const agents = `/cases/${id}/agents?${new URLSearchParams({ queue })}`;
    assert.equal(safeCaseReturn(agents), agents);
    const report = `/cases/${id}/report?${new URLSearchParams({ v: "2", queue })}`;
    assert.equal(safeCaseReturn(report), report);
    const currentReport = `/cases/${id}/report?${new URLSearchParams({ queue })}`;
    assert.equal(safeCaseReturn(currentReport), currentReport);
    for (const key of ["notes_focus", "notes_before"]) {
      const notePath = `/cases/${id}?${new URLSearchParams({ [key]: id, queue })}`;
      assert.equal(safeCaseReturn(notePath), notePath);
      assert.equal(safeCaseReturn(`/cases/${id}?${new URLSearchParams({ [key]: "bad", queue })}`), null);
    }
  }
  for (const queue of ["//example.com", "/alerts/inbox?status=ASSIGNED&status=REWORK", "/cases?next=https://example.com"]) {
    assert.equal(safeCaseReturn(`/cases/${id}?${new URLSearchParams({ queue })}`), null);
  }
  assert.equal(safeCaseReturn(`/cases/${id}?queue=%2Fcases&queue=%2Fcases`), null);
  assert.equal(safeCaseReturn(`/cases/${id}?notes_focus=${id}&notes_before=${id}&queue=%2Fcases`), null);
  assert.equal(safeCaseReturn(`/cases/${id}/report?v=0&queue=%2Fcases`), null);
  assert.equal(safeCaseReturn(`/cases/${id}/report?v=1&queue=%2F%2Fexample.com`), null);
  assert.equal(safeCaseReturn(`/cases/${id}/report?v=1&v=2&queue=%2Fcases`), null);
});

test("case return rejects external, encoded and non-case destinations", () => {
  for (const value of [null, {}, "", "//evil.example", "https://evil.example", `/cases/${id}?next=//evil.example`,
    `/cases/${id}/../admin`, `/cases/${id}%2f..`, `/cases/${id}\\evil`, `/cases/${id}/export`, "/cases/not-a-uuid"]) {
    assert.equal(safeCaseReturn(value), null);
  }
});

test("case return preserves only supported document, run, output and version selections", () => {
  assert.equal(safeCaseReturn(`/cases/${id}/report?v=1`), `/cases/${id}/report?v=1`);
  assert.equal(safeCaseReturn(`/cases/${id}/report?v=0`), null);
  assert.equal(safeCaseReturn(`/cases/${id}/report?v=1&next=//evil.example`), null);
  for (const [view, key, value] of [
    ["snapshot-selection", "output", id], ["recorded-provenance", "document", id],
    ["recorded-monitor", "run", id], ["recorded-review", "version", "12"],
  ]) {
    const path = `/workspace/${view}?case=${id}&${key}=${value}`;
    assert.equal(safeCaseReturn(path), path);
    assert.equal(safeCaseReturn(`${path}&next=//evil.example`), null);
    assert.equal(safeCaseReturn(`/workspace/${view}?case=${id}&${key}=invalid`), null);
  }
  assert.equal(safeCaseReturn(`/workspace/recorded-review?case=${id}&version=0`), null);
  assert.equal(safeCaseReturn(`/workspace/case-overview?case=${id}&run=${id}`), null);
});

test("document return paths preserve validated filters and reject unsafe nested destinations", () => {
  const list = `/cases/${id}/documents?status=PARSED&document_type=PASSPORT&offset=50`;
  assert.equal(safeCaseReturn(list), list);
  const nested = `/documents/${id}?${new URLSearchParams({ fields_page: "2", returnTo: list })}`;
  assert.equal(safeCaseReturn(nested), nested);
  const queue = "/alerts/inbox?status=ASSIGNED";
  const scopedList = `/cases/${id}/documents?${new URLSearchParams({ status: "PARSED", queue })}`;
  assert.equal(safeCaseReturn(scopedList), scopedList);
  const scopedDocument = `/documents/${id}?${new URLSearchParams({ returnTo: scopedList })}`;
  assert.equal(safeCaseReturn(scopedDocument), scopedDocument);
  assert.equal(safeCaseReturn(`/cases/${id}/documents?${new URLSearchParams({ queue: "//example.com" })}`), null);
  for (const back of ["https://evil.example", "//evil.example", `/cases/${id}/documents?status=PARSED&next=evil`]) {
    assert.equal(safeCaseReturn(`/documents/${id}?${new URLSearchParams({ returnTo: back })}`), null);
  }
  assert.equal(safeCaseReturn(`/cases/${id}/documents?status=PARSED&status=STORED`), null);
  assert.equal(safeCaseReturn(`/cases/${id}/documents?offset=1000001`), null);
  assert.equal(safeCaseReturn(`/documents/${id}?fields_page=0`), null);
  assert.equal(safeCaseReturn(`/cases/${id}/evidence/${id}?item=${id}`), `/cases/${id}/evidence/${id}?item=${id}`);
  assert.equal(safeCaseReturn(`/cases/${id}/evidence/${id}?item=invalid`), null);
  assert.equal(safeCaseReturn(`/cases/${id}/evidence?item=${id}`), `/cases/${id}/evidence?item=${id}`);
  assert.equal(safeCaseReturn(`/cases/${id}/evidence?item=${id}&next=//evil.example`), null);
});

test("selected evidence and snapshots retain a validated queue and reject unsafe query values", () => {
  const queue = "/alerts/inbox?status=ASSIGNED";
  for (const base of [`/cases/${id}/evidence`, `/cases/${id}/evidence/${id}`]) {
    const path = `${base}?${new URLSearchParams({ item: id, queue })}`;
    assert.equal(safeCaseReturn(path), path);
    assert.equal(safeCaseReturn(`${base}?${new URLSearchParams({ item: "bad", queue })}`), null);
    assert.equal(safeCaseReturn(`${base}?${new URLSearchParams({ item: id, queue: "//example.com" })}`), null);
    assert.equal(safeCaseReturn(`${path}&item=${id}`), null);
    assert.equal(safeCaseReturn(`${path}&next=%2F%2Fexample.com`), null);
  }
});
