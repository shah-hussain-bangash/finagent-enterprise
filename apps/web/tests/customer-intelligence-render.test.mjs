import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);
const caseId = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const sourceId = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
function page(evidence, calls) {
  const mocks = {
    "next/link": { __esModule: true, default: ({ href, children }) => React.createElement("a", { href }, children) },
    "@/components/ui": { Empty: ({ children }) => React.createElement("p", null, children), ErrorState: () => React.createElement("p", null, "Unavailable"), When: ({ iso }) => React.createElement("time", null, iso) },
    "@/components/ConnectedCaseNav": { ConnectedCaseNav: ({caseId, active}) => React.createElement("nav", {"data-case": caseId, "data-active": active}) },
    "@/lib/session": { requireSession: async () => { calls.push("authenticated"); } },
    "@/lib/api": { ApiRequestError: class extends Error {}, listCases: async () => ({items: [], next_cursor: null}), api: async (path) => { assert.equal(calls[0], "authenticated"); calls.push(path); return evidence; } },
  };
  const source = readFileSync(new URL("../app/workspace/customer-intelligence/page.tsx", import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, { exports });
  return exports.default;
}
test("shows only recorded profile sources in the selected case", async () => {
  const calls = [];
  const html = renderToStaticMarkup(await page({items: [
    {evidence_item_id: sourceId, source_type: "CUSTOMER_PROFILE", source_ref: "profile-a", source_system: "synthetic", freshness: "STALE", completeness: "PARTIAL", as_of: null, content: {profile: {customer_type: "INDIVIDUAL", kyc_status: "REVIEW", kyc_last_review: "2026-01-01", residence_country: "AE"}}},
    {evidence_item_id: "other", source_type: "TRANSACTIONS", source_ref: "transaction-only"},
  ]}, calls)({searchParams: Promise.resolve({case: caseId})}));
  assert.deepEqual(calls, ["authenticated", `/api/v1/cases/${caseId}/evidence`]);
  assert.ok(html.includes("profile-a"));
  assert.ok(html.includes("STALE"));
  assert.ok(html.includes("recorded customer source is stale"));
  assert.ok(html.includes("INDIVIDUAL"));
  assert.ok(html.includes("REVIEW"));
  assert.ok(html.includes("not a current risk assessment"));
  assert.ok(!html.includes("transaction-only"));
  assert.ok(html.includes(`/cases/${caseId}/evidence#evidence-${sourceId}`));
  assert.ok(html.includes("not a live customer directory"));
  assert.ok(html.includes(`data-case="${caseId}" data-active="customer"`));
});
test("unavailable profile fields do not imply a clean or current status", async () => {
  const html = renderToStaticMarkup(await page({items: [{evidence_item_id: sourceId, source_type: "CUSTOMER_PROFILE", source_ref: "profile-a", source_system: "synthetic", freshness: "STALE", completeness: "PARTIAL", as_of: null, content: {profile: {kyc_status: {unexpected: true}}}}]}, [])({searchParams: Promise.resolve({case: caseId})}));
  assert.ok(html.includes("Unavailable"));
  assert.ok(html.includes("may be incomplete or stale"));
});
test("does not claim absent data when source list is unavailable", async () => {
  const html = renderToStaticMarkup(await page({}, [])({searchParams: Promise.resolve({case: caseId})}));
  assert.ok(html.includes("Customer-profile sources are unavailable"));
});
test("malformed source records are disclosed instead of reported as absent", async () => {
  const html = renderToStaticMarkup(await page({items: [null, {source_type: "CUSTOMER_PROFILE", evidence_item_id: "invalid"}]}, [])({searchParams: Promise.resolve({case: caseId})}));
  assert.ok(html.includes("evidence source record(s) could not be read"));
  assert.ok(!html.includes("No customer-profile source was returned"));
});
test("unknown source freshness is not presented as fresh", async () => {
  const html = renderToStaticMarkup(await page({items: [{evidence_item_id: sourceId, source_type: "CUSTOMER_PROFILE", source_ref: "profile-a", source_system: "synthetic", freshness: "UNKNOWN", completeness: "PARTIAL", as_of: null}]}, [])({searchParams: Promise.resolve({case: caseId})}));
  assert.ok(html.includes("freshness of this customer source is unknown"));
});
test("does not request case evidence for an invalid identifier", async () => {
  const calls = [];
  const html = renderToStaticMarkup(await page({}, calls)({searchParams: Promise.resolve({case: "invalid"})}));
  assert.deepEqual(calls, ["authenticated"]);
  assert.ok(html.includes("case identifier is invalid"));
});
