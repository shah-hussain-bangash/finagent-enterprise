import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const source = readFileSync(new URL("../components/CasePageHeading.tsx", import.meta.url), "utf8");
const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX } }).outputText;
const exports = {};
new Function("require", "exports", "module", code)((id) => {
  if (id === "@/lib/case-return") return { safeCaseQueue: (value) => value === "/alerts/inbox?status=ASSIGNED" ? value : null };
  if (id === "react/jsx-runtime") return { jsx: React.createElement, jsxs: React.createElement };
  throw new Error(`Unexpected dependency: ${id}`);
}, exports, { exports });

test("case heading uses a direct return link and preserves only validated context", () => {
  const props = { caseId: "case-1", title: "Audit", description: "Review", queue: "/alerts/inbox?status=ASSIGNED" };
  const html = renderToStaticMarkup(React.createElement(exports.CasePageHeading, props));
  assert.ok(html.includes('<a href="/cases/case-1?queue=%2Falerts%2Finbox%3Fstatus%3DASSIGNED">'));
  const unsafe = renderToStaticMarkup(React.createElement(exports.CasePageHeading, { ...props, queue: "//example.com" }));
  assert.ok(unsafe.includes('<a href="/cases/case-1">'));
});
