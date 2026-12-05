import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);
const source = readFileSync(new URL("../components/ConnectedCaseNav.tsx", import.meta.url), "utf8");
const code = ts.transpileModule(source, {compilerOptions: {module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true}}).outputText;
const exports = {};
const mocks = {"next/link": {__esModule: true, default: ({href, children, prefetch, ...props}) => React.createElement("a", {href, ...props}, children)}};
new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, {exports});

test("preserves the selected case across customer, sanctions and transaction views", () => {
  const caseId = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
  const html = renderToStaticMarkup(React.createElement(exports.ConnectedCaseNav, {caseId, active: "sanctions"}));
  for (const route of ["customer-intelligence", "recorded-sanctions", "recorded-transactions"]) assert.ok(html.includes(`/workspace/${route}?case=${caseId}`));
  assert.match(html, /href="[^"]*recorded-sanctions[^"]*" aria-current="page"/);
  assert.equal((html.match(/aria-current="page"/g) ?? []).length, 1);
});
