import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";
import { loadComponent } from "./load-component.mjs";

const require = createRequire(import.meta.url);
function loadPage() {
  const mocks = {
    "@/components/CasePageHeading": { CasePageHeading: ({ title }) => React.createElement("h1", null, title) },
    "next/link": { __esModule: true, default: ({ href, children }) => React.createElement("a", { href }, children) },
    "@/app/actions": { uploadDocument() {} },
    "@/components/SubmitButton": { SubmitButton: ({ children }) => React.createElement("button", null, children) },
    "@/components/ui": { Empty: ({ children }) => React.createElement("p", null, children), ErrorState: () => null, Flash: () => null, Tabs: () => null, When: () => null },
    "@/lib/session": { requireSession: async () => {} },
    "@/lib/case-return": { safeCaseQueue: (value) => value === "/alerts/inbox?status=ASSIGNED" ? value : null },
    "@/lib/document-upload-return": { documentUploadReturn: (caseId, back) => back ?? `/cases/${caseId}/documents` },
    "@/lib/api": { load: async () => ({ data: { items: [{ document_id: "doc-1", title: "Synthetic document", current_version_no: 1 }], can_upload: true, applied_pagination: { offset: 0, limit: 50 }, next_offset: null }, error: null }) },
  };
  mocks["@/components/UploadDocumentForm"] = loadComponent("UploadDocumentForm", mocks);
  const source = readFileSync(new URL("../app/cases/[id]/documents/page.tsx", import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, { exports });
  return exports.default;
}

test("an interrupted upload requires reload and retains the document list", async () => {
  const html = renderToStaticMarkup(await loadPage()({ params: Promise.resolve({ id: "case-1" }), searchParams: Promise.resolve({ error: "CONNECTION_ERROR: Outcome unknown" }) }));
  assert.ok(html.includes("Reload documents"));
  assert.ok(html.includes('href="/cases/case-1/documents"'));
  assert.ok(html.includes("Synthetic document"));
  assert.ok(!html.includes('name="file"'));
});

test("normal document view still offers upload", async () => {
  const html = renderToStaticMarkup(await loadPage()({ params: Promise.resolve({ id: "case-1" }), searchParams: Promise.resolve({}) }));
  assert.ok(html.includes('name="file"'));
  assert.ok(html.includes("Synthetic document"));
});
test("document list carries the inbox context through filtering and document links", async () => {
  const html = renderToStaticMarkup(await loadPage()({ params: Promise.resolve({ id: "case-1" }), searchParams: Promise.resolve({ queue: "/alerts/inbox?status=ASSIGNED" }) }));
  assert.ok(html.includes('type="hidden" name="queue" value="/alerts/inbox?status=ASSIGNED"'));
  assert.ok(html.includes('queue%3D%252Falerts%252Finbox%253Fstatus%253DASSIGNED'));
});
