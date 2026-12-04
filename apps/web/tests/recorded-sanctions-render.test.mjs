import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);
const caseId = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
function page(evidence, calls) {
  const mocks = {
    "next/link": { __esModule: true, default: ({href, children}) => React.createElement("a", {href}, children) },
    "@/components/ui": { Empty: ({children}) => React.createElement("p", null, children), ErrorState: () => React.createElement("p", null, "Unavailable"), When: () => null },
    "@/components/ConnectedCaseNav": { ConnectedCaseNav: ({caseId, active}) => React.createElement("nav", {"data-case": caseId, "data-active": active}) },
    "@/lib/session": { requireSession: async () => { calls.push("authenticated"); } },
    "@/lib/api": { ApiRequestError: class extends Error {}, listCases: async () => ({items: [], next_cursor: null}), api: async path => { assert.equal(calls[0], "authenticated"); calls.push(path); return evidence; } },
  };
  const source = readFileSync(new URL("../app/workspace/recorded-sanctions/page.tsx", import.meta.url), "utf8");
  const code = ts.transpileModule(source, {compilerOptions: {module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true}}).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, {exports});
  return exports.default;
}
test("shows only case-scoped recorded sanctions sources without claiming a decision", async () => {
  const calls = [];
  const html = renderToStaticMarkup(await page({items: [
    {evidence_item_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", source_type: "SANCTIONS_SUMMARY", source_ref: "summary-one", source_system: "synthetic", freshness: "STALE", completeness: "PARTIAL", as_of: null, content: {summary: {screening_status: "POTENTIAL_MATCH_PENDING_REVIEW", list_version: "synthetic-v1", screened_at: "2026-01-01T00:00:00Z"}}},
    {evidence_item_id: "other", source_type: "CUSTOMER_PROFILE", source_ref: "profile-only"},
  ]}, calls)({searchParams: Promise.resolve({case: caseId})}));
  assert.deepEqual(calls, ["authenticated", `/api/v1/cases/${caseId}/evidence`]);
  assert.ok(html.includes("summary-one"));
  assert.ok(html.includes("STALE"));
  assert.ok(html.includes("recorded sanctions source is stale"));
  assert.ok(html.includes("Potential match pending review"));
  assert.ok(html.includes("synthetic-v1"));
  assert.ok(html.includes("not a current screening result or a decision"));
  assert.ok(!html.includes("profile-only"));
  assert.ok(html.includes("does not run screening"));
  assert.ok(html.includes(`data-case="${caseId}" data-active="sanctions"`));
  assert.ok(html.includes(`/cases/${caseId}/evidence#evidence-bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb`));
});
test("missing or unknown summary fields are not interpreted as a clear result", async () => {
  const html = renderToStaticMarkup(await page({items: [{evidence_item_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", source_type: "SANCTIONS_SUMMARY", source_ref: "summary", source_system: "synthetic", freshness: "STALE", completeness: "PARTIAL", as_of: null, content: {summary: {screening_status: "UNEXPECTED", list_version: {}, screened_at: "bad"}}}]}, [])({searchParams: Promise.resolve({case: caseId})}));
  assert.ok(html.includes("Unavailable or unrecognized"));
  assert.ok(!html.includes("No match reported"));
});
test("malformed source records are disclosed instead of reported as absent", async () => {
  const html = renderToStaticMarkup(await page({items: [null, {source_type: "SANCTIONS_SUMMARY", evidence_item_id: "invalid"}]}, [])({searchParams: Promise.resolve({case: caseId})}));
  assert.ok(html.includes("evidence source record(s) could not be read"));
  assert.ok(!html.includes("No sanctions-summary source was returned"));
});
test("unknown source freshness is not presented as fresh", async () => {
  const html = renderToStaticMarkup(await page({items: [{evidence_item_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", source_type: "SANCTIONS_SUMMARY", source_ref: "summary", source_system: "synthetic", freshness: "UNKNOWN", completeness: "PARTIAL", as_of: null}]}, [])({searchParams: Promise.resolve({case: caseId})}));
  assert.ok(html.includes("freshness of this sanctions source is unknown"));
});
test("empty sanctions evidence does not imply screening or a clear result", async () => {
  const html = renderToStaticMarkup(await page({items: []}, [])({searchParams: Promise.resolve({case: caseId})}));
  assert.ok(html.includes("does not establish that screening occurred or that no match exists"));
});
test("invalid identifiers do not trigger evidence requests", async () => {
  const calls = [];
  const html = renderToStaticMarkup(await page({}, calls)({searchParams: Promise.resolve({case: "invalid"})}));
  assert.deepEqual(calls, ["authenticated"]);
  assert.ok(html.includes("case identifier is invalid"));
});
