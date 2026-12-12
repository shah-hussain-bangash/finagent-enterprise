import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);
function page(calls, result = (status) => ({ items: [], next_cursor: null, applied_filters: { status } })) {
  const labels = { RECEIVED: "Received", ASSIGNED: "Assigned", INVESTIGATING: "Investigating", BLOCKED: "Blocked", AWAITING_REVIEW: "Awaiting review", REWORK: "Rework", APPROVED: "Approved", FINALIZING: "Finalizing - external update pending", COMPLETED: "Completed", CANCELLED: "Cancelled" };
  const mocks = {
    "next/link": { __esModule: true, default: ({ href, children }) => React.createElement("a", { href }, children) },
    "@/components/StatusBadge": { CASE_STATUS_LABEL: labels, StatusBadge: () => null },
    "@/components/ui": { Empty: ({ children }) => React.createElement("p", null, children), ErrorState: () => null, When: () => null },
    "@/lib/session": { requireSession: async () => ({}) },
    "@/lib/api": { ApiRequestError: class extends Error {}, listCases: async (...args) => { calls.push(args); return result(...args); } },
  };
  const source = readFileSync(new URL("../app/cases/page.tsx", import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, { exports });
  return exports.default;
}

test("case status filter uses readable labels while retaining service values", async () => {
  const calls = [];
  const html = renderToStaticMarkup(await page(calls)({ searchParams: Promise.resolve({ status: "AWAITING_REVIEW" }) }));
  assert.deepEqual(calls[0], ["AWAITING_REVIEW", undefined, "/cases?status=AWAITING_REVIEW", undefined, undefined, undefined]);
  assert.match(html, /value="AWAITING_REVIEW"[^>]*>Awaiting review/);
});

test("empty later page directs the analyst to the first page with the filter preserved", async () => {
  const calls = [];
  const html = renderToStaticMarkup(await page(calls)({ searchParams: Promise.resolve({ status: "BLOCKED", cursor: "next" }) }));
  assert.deepEqual(calls[0], ["BLOCKED", "next", "/cases?status=BLOCKED", undefined, undefined, undefined]);
  assert.ok(html.includes("No cases were returned on this page"));
  assert.ok(html.includes('href="/cases?status=BLOCKED"'));
});

test("navigates two full synthetic case pages without losing the status filter", async () => {
  const calls = [];
  const row = (number) => ({
    case_id: `${number.toString(16).padStart(8, "0")}-aaaa-4aaa-8aaa-aaaaaaaaaaaa`,
    status: "INVESTIGATING", priority: "HIGH", alert_type: "SYNTHETIC", source_alert_id: `alert-${number}`,
    created_at: null, updated_at: null,
  });
  const pageSize = 50;
  const queue = page(calls, (status, cursor) => ({
    items: Array.from({ length: pageSize }, (_, index) => row(index + (cursor ? pageSize : 0))),
    next_cursor: cursor ? null : "next /+",
    applied_filters: { status },
  }));
  const first = renderToStaticMarkup(await queue({ searchParams: Promise.resolve({ status: "INVESTIGATING" }) }));
  assert.equal((first.match(/alert-\d+/g) ?? []).length, pageSize);
  assert.match(first, /alert-0/);
  assert.ok(first.includes('<a href="/cases/00000000-aaaa-4aaa-8aaa-aaaaaaaaaaaa?queue=%2Fcases%3Fstatus%3DINVESTIGATING">'));
  assert.doesNotMatch(first, /alert-50(?:<|\s)/);
  assert.ok(first.includes('href="/cases?status=INVESTIGATING&amp;cursor=next+%2F%2B"'));
  const second = renderToStaticMarkup(await queue({ searchParams: Promise.resolve({ status: "INVESTIGATING", cursor: "next /+" }) }));
  assert.equal((second.match(/alert-\d+/g) ?? []).length, pageSize);
  assert.match(second, /alert-50/);
  assert.match(second, /alert-99/);
  assert.ok(second.includes('href="/cases?status=INVESTIGATING"'));
  assert.deepEqual(calls, [["INVESTIGATING", undefined, "/cases?status=INVESTIGATING", undefined, undefined, undefined], ["INVESTIGATING", "next /+", "/cases?status=INVESTIGATING", undefined, undefined, undefined]]);
});

test("case status filter rejects a response without service confirmation", async () => {
  const unconfirmed = page([], () => ({ items: [{ case_id: "12345678-example", source_alert_id: "unexpected" }], next_cursor: null }));
  const html = renderToStaticMarkup(await unconfirmed({ searchParams: Promise.resolve({ status: "COMPLETED" }) }));
  assert.ok(html.includes("selected filter is unavailable"));
  assert.ok(!html.includes("unexpected"));
});

test("direct assignment filter is confirmed by the service and preserved across pages", async () => {
  const calls = [];
  const render = page(calls, () => ({ items: [], next_cursor: "next", applied_filters: { assigned_to_me: true } }));
  const html = renderToStaticMarkup(await render({ searchParams: Promise.resolve({ assigned_to_me: "true" }) }));
  assert.deepEqual(calls[0], [undefined, undefined, "/cases?assigned_to_me=true", undefined, undefined, true]);
  assert.ok(html.includes('href="/cases?assigned_to_me=true&amp;cursor=next"'));
  assert.ok(html.includes("delegated assignments are excluded"));
  const unavailable = renderToStaticMarkup(await page([], () => ({items: [], next_cursor: null}))({ searchParams: Promise.resolve({ assigned_to_me: "true" }) }));
  assert.ok(unavailable.includes("selected filter is unavailable"));
});

test("repeated queue filters never fall back to an unfiltered case list", async () => {
  for (const key of ["case_ref", "alert_ref", "status", "priority", "assigned_to_me", "cursor"]) {
    const calls = [];
    const html = renderToStaticMarkup(await page(calls)({ searchParams: Promise.resolve({ [key]: ["one", "two"] }) }));
    assert.deepEqual(calls, []);
    assert.ok(html.includes("provided more than once"));
    assert.ok(html.includes('href="/cases"'));
  }
});

test("exact alert reference is confirmed and preserved through queue navigation", async () => {
  const calls = [];
  const reference = "SRC:123/456";
  const render = page(calls, () => ({ items: [], next_cursor: "next", applied_filters: { alert_ref: reference } }));
  const html = renderToStaticMarkup(await render({ searchParams: Promise.resolve({ alert_ref: reference }) }));
  assert.equal(calls[0][7], reference);
  assert.ok(html.includes('href="/cases?alert_ref=SRC%3A123%2F456&amp;cursor=next"'));
  const unsupported = renderToStaticMarkup(await page([], () => ({ items: [{ case_id: "unexpected" }], next_cursor: null }))({ searchParams: Promise.resolve({ alert_ref: reference }) }));
  assert.ok(unsupported.includes("selected filter is unavailable"));
  assert.ok(!unsupported.includes("unexpected"));
  const invalidCalls = [];
  const invalid = renderToStaticMarkup(await page(invalidCalls)({ searchParams: Promise.resolve({ alert_ref: "bad reference" }) }));
  assert.deepEqual(invalidCalls, []);
  assert.ok(invalid.includes("alert reference is invalid"));
});
