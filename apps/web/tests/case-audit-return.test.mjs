import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);
test("audit uses the validated inbox return for sign-in and navigation", async () => {
  const queue = "/alerts/inbox?status=ASSIGNED";
  const calls = [];
  const mocks = {
    "@/components/CasePageHeading": { CasePageHeading: ({ queue: q }) => React.createElement("p", null, q) },
    "@/components/AuditTable": { AuditTable: () => null },
    "@/components/ui": { ErrorState: () => null, Tabs: ({ queue: q }) => React.createElement("p", null, q) },
    "@/lib/session": { requireSession: async (path) => calls.push(path) },
    "@/lib/api": { load: async (_path, back) => { calls.push(back); return { data: { items: [] }, error: null }; } },
    "@/lib/case-return": { safeCaseQueue: (value) => value === queue ? value : null },
  };
  const source = readFileSync(new URL("../app/cases/[id]/audit/page.tsx", import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, { exports });
  const html = renderToStaticMarkup(await exports.default({ params: Promise.resolve({ id: "case-1" }), searchParams: Promise.resolve({ queue }) }));
  const path = `/cases/case-1/audit?${new URLSearchParams({ queue })}`;
  assert.deepEqual(calls, [path, path]);
  assert.ok(html.includes("/alerts/inbox?status=ASSIGNED"));
});
