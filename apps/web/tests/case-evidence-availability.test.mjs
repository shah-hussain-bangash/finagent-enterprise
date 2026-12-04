import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";
import { loadComponent } from "./load-component.mjs";

const require = createRequire(import.meta.url);
function loadPage(evidence, snapshots) {
  const mocks = {
    "next/link": { __esModule: true, default: ({ href, children }) => React.createElement("a", { href }, children) },
    "@/app/workspace/evidence-briefing/EvidenceSearch": { EvidenceSearch: () => null },
    "@/components/DocumentEvidenceLink": { DocumentEvidenceLink: () => null },
    "@/components/CasePageHeading": { CasePageHeading: ({ title }) => React.createElement("h1", null, title) },
    "@/app/actions": { freezeSnapshot() {}, resolveConflict() {} },
    "@/components/SubmitButton": { SubmitButton: ({ children }) => React.createElement("button", null, children) },
    "@/components/ui": { Empty: ({ children }) => React.createElement("p", null, children), ErrorState: ({ what }) => React.createElement("p", null, `${what} unavailable`), Flash: () => null, Json: () => null, Tabs: () => null, When: () => null },
    "@/lib/session": { requireSession: async () => {} },
    "@/lib/api": { load: async (path) => path.endsWith("/snapshots") ? snapshots : evidence },
  };
  mocks["@/components/ResolveConflictForm"] = loadComponent("ResolveConflictForm", mocks);
  mocks["@/components/FreezeSnapshotForm"] = loadComponent("FreezeSnapshotForm", mocks);
  const source = readFileSync(new URL("../app/cases/[id]/evidence/page.tsx", import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, { exports });
  return exports.default;
}
async function render(evidence, snapshots, search = {}) {
  return renderToStaticMarkup(await loadPage(evidence, snapshots)({ params: Promise.resolve({ id: "case-1" }), searchParams: Promise.resolve(search) }));
}
test("distinguishes unavailable history from an empty history and hides snapshot action when evidence is unavailable", async () => {
  const html = await render({ data: null, error: {} }, { data: null, error: {} });
  assert.ok(html.includes("Evidence unavailable"));
  assert.ok(html.includes("Snapshot history unavailable"));
  assert.ok(!html.includes("No snapshots were returned"));
  assert.ok(!html.includes("Freeze current evidence"));
});
test("shows a genuinely empty snapshot history when available", async () => {
  const html = await render({ data: { items: [], gaps: [], conflicts: [], requirements_version: "v1" }, error: null }, { data: { items: [] }, error: null });
  assert.ok(html.includes("No snapshots were returned for this case"));
  assert.ok(html.includes("Freeze current evidence"));
});
test("requires an explicit choice when resolving conflicting evidence", async () => {
  const conflict = { conflict_id: "conflict-1", field_key: "name", value_a: null, value_b: "Example", status: "OPEN" };
  const html = await render({ data: { items: [], gaps: [], conflicts: [conflict], requirements_version: "v1" }, error: null }, { data: { items: [] }, error: null });
  assert.match(html, /<select[^>]*name="resolution"[^>]*required/);
  assert.match(html, /<option value="" disabled="" selected="">Choose a resolution<\/option>/);
  assert.ok(html.includes("value not available"));
});

test("an interrupted evidence action keeps records visible but requires a reload", async () => {
  const conflict = { conflict_id: "conflict-1", field_key: "name", value_a: "A", value_b: "B", status: "OPEN" };
  const html = await render({ data: { items: [], gaps: [], conflicts: [conflict], requirements_version: "v1" }, error: null }, { data: { items: [] }, error: null }, { error: "CONNECTION_ERROR: Outcome unknown" });
  assert.ok(html.includes("Reload evidence"));
  assert.ok(html.includes('href="/cases/case-1/evidence"'));
  assert.ok(html.includes("Contradictory records"));
  assert.ok(!html.includes("Freeze current evidence"));
  assert.ok(!html.includes("Record resolution"));
});

test("warns when a searched evidence item is no longer current", async () => {
  const item = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
  const html = await render({ data: { items: [], gaps: [], conflicts: [], requirements_version: "v1" }, error: null }, { data: { items: [] }, error: null }, { item });
  assert.ok(html.includes("no longer in the current case evidence"));
});

test("identifies and opens a selected current evidence item", async () => {
  const itemId = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
  const item = { evidence_item_id: itemId, source_type: "DOCUMENT_EXTRACTION", source_ref: "synthetic", source_system: "test", version_no: 1, content_hash: "abc123", freshness: "CURRENT", completeness: "COMPLETE", as_of: null, content: {} };
  const html = await render({ data: { items: [item], gaps: [], conflicts: [], requirements_version: "v1" }, error: null }, { data: { items: [] }, error: null }, { item: itemId });
  assert.ok(html.includes("Selected item"));
  assert.ok(html.includes(`id="evidence-${itemId}"`));
  assert.match(html, /<details open=""/);
});
