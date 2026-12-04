import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);
function render(pathname, includeCapabilities = false, includeApprovals = false, includeEvaluations = false, includeOperations = false, showAuthenticator = false) {
  const iconSource = readFileSync(new URL("../components/PortalIcon.tsx", import.meta.url), "utf8");
  const iconCode = ts.transpileModule(iconSource, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
  const iconExports = {};
  new Function("require", "exports", "module", iconCode)(require, iconExports, { exports: iconExports });
  const mocks = {
    "next/link": { __esModule: true, default: ({ href, children, ...props }) => React.createElement("a", { href, ...props }, children) },
    "next/navigation": { usePathname: () => pathname },
    "@/components/PortalIcon": iconExports,
  };
  const source = readFileSync(new URL("../components/MainNavigation.tsx", import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, { exports });
  return renderToStaticMarkup(React.createElement(exports.MainNavigation, { showAuthenticator, items: [{ href: "/", label: "Overview" }, { href: "/cases", label: "Case queue" }, { href: "/workspace", label: "Workspace" }, ...(includeCapabilities ? [{ href: "/capabilities", label: "Capabilities" }] : []), ...(includeApprovals ? [{ href: "/approvals", label: "Approvals" }] : []), ...(includeEvaluations ? [{ href: "/evaluations", label: "Evaluations" }] : []), ...(includeOperations ? [{ href: "/operations", label: "Operations" }] : [])] }));
}
test("additional scope links appear only when capability map access is available", () => {
  const html = render("/", true);
  assert.ok(html.includes("Planned or under review"));
  assert.ok(html.includes("Sanctions screening"));
  assert.ok(html.includes("Regulatory reporting"));
  assert.ok(html.includes("Security center"));
  assert.ok(html.includes('href="/capabilities#capability-18"'));
  assert.ok(html.includes('href="/workspace/evidence-briefing"'));
  assert.ok(html.includes('href="/workspace/evidence-briefing#evidence-quality"'));
  assert.ok(html.includes('href="/workspace/recorded-transactions"'));
  assert.ok(!html.includes("Review center"));
  assert.ok(render("/", true, true).includes("Review center"));
  assert.ok(!html.includes('href="/workspace/evaluation-comparison"'));
  assert.ok(render("/", true, false, true).includes('href="/workspace/evaluation-comparison"'));
  assert.ok(!html.includes('href="/operations#dashboard-heading"'));
  assert.ok(!html.includes('href="/security"'));
  const permitted = render("/", true, false, false, true, true);
  assert.ok(permitted.includes('href="/operations#dashboard-heading"'));
  assert.ok(permitted.includes('href="/security"'));
  assert.ok(!render("/").includes("Sanctions screening"));
});
test("marks the matching case section as current, including nested case pages", () => {
  const html = render("/cases/example/evidence");
  assert.match(html, /href="\/cases" aria-current="page"/);
  assert.equal((html.match(/aria-current="page"/g) ?? []).length, 1);
});
test("navigation icons are decorative and leave readable link names", () => {
  const html = render("/");
  assert.equal((html.match(/aria-hidden="true"/g) ?? []).length, 3);
  assert.match(html, /<span>Overview<\/span>/);
  assert.match(html, /<span>Case queue<\/span>/);
});
test("only marks overview current on the overview route", () => {
  const html = render("/");
  assert.match(html, /href="\/" aria-current="page"/);
  assert.equal((html.match(/aria-current="page"/g) ?? []).length, 1);
});
