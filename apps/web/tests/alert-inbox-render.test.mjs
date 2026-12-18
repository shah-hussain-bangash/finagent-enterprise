import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);
function page(result, calls) {
  const mocks = {
    "next/link": { __esModule: true, default: ({ href, children }) => React.createElement("a", { href }, children) },
    "@/components/StatusBadge": { CASE_STATUS_LABEL: {ASSIGNED: "Assigned"}, StatusBadge: ({ status }) => React.createElement("span", null, status) },
    "@/components/ui": { Empty: ({ children }) => React.createElement("p", null, children), ErrorState: () => React.createElement("p", null, "Inbox unavailable"), When: ({ iso }) => React.createElement("time", null, iso) },
    "@/lib/session": { requireSession: async () => { calls.push("session"); } },
    "@/lib/api": { ApiRequestError: class extends Error {}, listCases: async (_status, cursor) => { calls.push(cursor); return result; } },
  };
  const source = readFileSync(new URL("../app/alerts/inbox/page.tsx", import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, { exports });
  return exports.default;
}

test("inbox uses scoped cases, explains limitations, and preserves pagination", async () => {
  const calls = [];
  const inbox = page({ items: [{ case_id: "12345678-example", source_alert_id: "alert-1", alert_type: "SYNTHETIC", source_system: "mock", status: "ASSIGNED", created_at: "2026-01-01" }], next_cursor: "next /+" }, calls);
  const html = renderToStaticMarkup(await inbox({ searchParams: Promise.resolve({ cursor: "previous" }) }));
  assert.deepEqual(calls, ["session", "previous"]);
  assert.ok(html.includes("Alerts without an accessible case and intake failures are not shown"));
  assert.ok(html.includes("alert-1"));
  assert.ok(html.includes('href="/cases/12345678-example?queue=%2Falerts%2Finbox"'));
  assert.ok(html.includes('href="/alerts/inbox?cursor=next+%2F%2B"'));
});

test("inbox displays an honest empty state", async () => {
  const html = renderToStaticMarkup(await page({ items: [], next_cursor: null }, [])({ searchParams: Promise.resolve({}) }));
  assert.ok(html.includes("No case-linked alerts are available in your scope"));
});

test("alert type filter is confirmed by the service and preserved across pages", async () => {
  const html = renderToStaticMarkup(await page({items: [], next_cursor: "next", applied_filters: {alert_type: "TM_STRUCTURING"}}, [])({searchParams: Promise.resolve({alert_type: "tm_structuring"})}));
  assert.ok(html.includes('value="TM_STRUCTURING"'));
  assert.ok(html.includes('href="/alerts/inbox?alert_type=TM_STRUCTURING&amp;cursor=next"'));
  const unsupported = renderToStaticMarkup(await page({items: [], next_cursor: null}, [])({searchParams: Promise.resolve({alert_type: "TM_STRUCTURING"})}));
  assert.ok(unsupported.includes("selected filter is unavailable"));
  assert.ok(!unsupported.includes("No case-linked alerts are available"));
});
test("priority filter is confirmed by the service and preserved with other filters", async () => {
  const html = renderToStaticMarkup(await page({items: [], next_cursor: "next", applied_filters: {alert_type: "TM_STRUCTURING", status: "ASSIGNED", priority: "HIGH"}}, [])({searchParams: Promise.resolve({alert_type: "TM_STRUCTURING", status: "ASSIGNED", priority: "HIGH"})}));
  assert.ok(html.includes('href="/alerts/inbox?alert_type=TM_STRUCTURING&amp;status=ASSIGNED&amp;priority=HIGH&amp;cursor=next"'));
  const unsupported = renderToStaticMarkup(await page({items: [], next_cursor: null, applied_filters: {}}, [])({searchParams: Promise.resolve({priority: "HIGH"})}));
  assert.ok(unsupported.includes("selected filter is unavailable"));
  const calls = [];
  const invalid = renderToStaticMarkup(await page({items: [], next_cursor: null}, calls)({searchParams: Promise.resolve({priority: "BAD"})}));
  assert.deepEqual(calls, ["session"]);
  assert.ok(invalid.includes("case priority is invalid"));
});
test("direct assignment filter requires service confirmation and remains on pagination", async () => {
  const html = renderToStaticMarkup(await page({items: [], next_cursor: "next", applied_filters: {assigned_to_me: true}}, [])({searchParams: Promise.resolve({assigned_to_me: "true"})}));
  assert.ok(html.includes('href="/alerts/inbox?assigned_to_me=true&amp;cursor=next"'));
  assert.ok(html.includes("delegated assignments are excluded"));
  const unsupported = renderToStaticMarkup(await page({items: [], next_cursor: null, applied_filters: {}}, [])({searchParams: Promise.resolve({assigned_to_me: "true"})}));
  assert.ok(unsupported.includes("selected filter is unavailable"));
  const calls = [];
  const invalid = renderToStaticMarkup(await page({items: [], next_cursor: null}, calls)({searchParams: Promise.resolve({assigned_to_me: "false"})}));
  assert.deepEqual(calls, ["session"]);
  assert.ok(invalid.includes("assignment filter is invalid"));
});

test("invalid alert types do not query the service", async () => {
  const calls = [];
  const html = renderToStaticMarkup(await page({items: [], next_cursor: null}, calls)({searchParams: Promise.resolve({alert_type: "BAD!"})}));
  assert.deepEqual(calls, ["session"]);
  assert.ok(html.includes("No results are shown"));
});

test("case status and alert type remain together during paging", async () => {
  const html = renderToStaticMarkup(await page({items: [], next_cursor: "next", applied_filters: {alert_type: "TM_STRUCTURING", status: "ASSIGNED"}}, [])({searchParams: Promise.resolve({alert_type: "TM_STRUCTURING", status: "ASSIGNED"})}));
  assert.ok(html.includes('value="ASSIGNED" selected=""'));
  assert.ok(html.includes('href="/alerts/inbox?alert_type=TM_STRUCTURING&amp;status=ASSIGNED&amp;cursor=next"'));
  const unsupported = renderToStaticMarkup(await page({items: [], next_cursor: null, applied_filters: {}}, [])({searchParams: Promise.resolve({status: "ASSIGNED"})}));
  assert.ok(unsupported.includes("selected filter is unavailable"));
  const calls = [];
  const invalid = renderToStaticMarkup(await page({items: [], next_cursor: null}, calls)({searchParams: Promise.resolve({status: "UNKNOWN"})}));
  assert.deepEqual(calls, ["session"]);
  assert.ok(invalid.includes("selected case status is invalid"));
});

test("case links retain validated inbox filters without retaining the page cursor", async () => {
  const item = { case_id: "12345678-example", source_alert_id: "alert-1", alert_type: "TM_STRUCTURING", source_system: "mock", status: "ASSIGNED", created_at: "2026-01-01" };
  const html = renderToStaticMarkup(await page({ items: [item], next_cursor: null, applied_filters: { alert_type: "TM_STRUCTURING", status: "ASSIGNED" } }, [])({ searchParams: Promise.resolve({ alert_type: "TM_STRUCTURING", status: "ASSIGNED", cursor: "old" }) }));
  assert.ok(html.includes('queue=%2Falerts%2Finbox%3Falert_type%3DTM_STRUCTURING%26status%3DASSIGNED'));
  assert.ok(!html.includes('cursor%3Dold'));
});

test("repeated inbox filters never fall back to an unfiltered alert list", async () => {
  for (const key of ["alert_type", "status", "priority", "assigned_to_me", "cursor"]) {
    const calls = [];
    const html = renderToStaticMarkup(await page({ items: [], next_cursor: null }, calls)({ searchParams: Promise.resolve({ [key]: ["one", "two"] }) }));
    assert.deepEqual(calls, ["session"]);
    assert.ok(html.includes("provided more than once"));
    assert.ok(html.includes('href="/alerts/inbox"'));
  }
});
