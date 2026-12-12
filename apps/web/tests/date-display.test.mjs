import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);
const source = readFileSync(new URL("../components/ui.tsx", import.meta.url), "utf8");
const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
const exports = {};
new Function("require", "exports", "module", code)((id) => id === "next/link" ? { __esModule: true, default: ({ href, children }) => React.createElement("a", { href }, children) } : id === "@/lib/case-return" ? { safeCaseQueue: (value) => value === "/alerts/inbox?status=ASSIGNED" ? value : null } : require(id), exports, { exports });
test("displays an invalid date without crashing the page", () => {
  assert.ok(renderToStaticMarkup(React.createElement(exports.When, { iso: "not-a-date" })).includes("Invalid date"));
});
test("displays valid dates in UTC", () => {
  assert.ok(renderToStaticMarkup(React.createElement(exports.When, { iso: "2026-10-19T10:31:09Z" })).includes("2026-10-19 10:31:09 UTC"));
});
test("structured details are named and keyboard focusable", () => {
  const html = renderToStaticMarkup(React.createElement(exports.Json, { value: { example: "synthetic" } }));
  assert.ok(html.includes('aria-label="Structured details"'));
  assert.ok(html.includes('tabindex="0"'));
});
test("overview and evidence tabs retain a validated inbox return", () => {
  const html = renderToStaticMarkup(React.createElement(exports.Tabs, { caseId: "case-1", active: "", queue: "/alerts/inbox?status=ASSIGNED" }));
  assert.ok(html.includes('/cases/case-1/evidence?queue=%2Falerts%2Finbox%3Fstatus%3DASSIGNED'));
  assert.ok(html.includes('/cases/case-1/audit?queue=%2Falerts%2Finbox%3Fstatus%3DASSIGNED'));
  assert.ok(html.includes('/cases/case-1/agents?queue=%2Falerts%2Finbox%3Fstatus%3DASSIGNED'));
  assert.ok(html.includes('/cases/case-1/report?queue=%2Falerts%2Finbox%3Fstatus%3DASSIGNED'));
  assert.ok(html.includes('/cases/case-1/documents?queue=%2Falerts%2Finbox%3Fstatus%3DASSIGNED'));
  assert.ok(html.includes('/cases/case-1?queue=%2Falerts%2Finbox%3Fstatus%3DASSIGNED'));
  const unsafe = renderToStaticMarkup(React.createElement(exports.Tabs, { caseId: "case-1", active: "", queue: "//example.com" }));
  assert.ok(!unsafe.includes('queue='));
});
