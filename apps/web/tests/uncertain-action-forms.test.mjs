import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);
for (const [component, action, props, button, refresh] of [
  ["StartInvestigationForm", "startInvestigation", { caseId: "case-1", requestKey: "key" }, "Start investigation", "Refresh case"],
  ["SubmitReportForm", "submitReport", { caseId: "case-1", version: 1, requestKey: "key" }, "Submit version 1", "Refresh report"],
  ["CaseNoteForm", "addCaseNote", { caseId: "case-1", noteId: "note-1" }, "Record note", "Open recorded notes in a new tab"],
  ["ResolveConflictForm", "resolveConflict", { caseId: "case-1", conflictId: "conflict-1" }, "Record resolution", "Refresh evidence"],
  ["ReopenCaseForm", "reopenCase", { caseId: "case-1", recordVersion: 1 }, "Reopen case", "Reload case"],
  ["CaseStatusForm", "updateCase", { caseId: "case-1", recordVersion: 1, blocked: false }, "Mark blocked", "Reload case"],
  ["ReportEditForm", "editReport", { caseId: "case-1", version: 1, sections: [] }, "Save as new version", "Open recorded report in a new tab"],
  ["UploadDocumentForm", "uploadDocument", { caseId: "case-1", requestKey: "key" }, "Upload", "Reload documents"],
  ["ResumeWorkflowForm", "resumeRun", { runId: "run-1", action: "RETRY", returnPath: "/workflows/run-1", label: "Reason", button: "Retry" }, "Retry", "Reload status"],
  ["FreezeSnapshotForm", "freezeSnapshot", { caseId: "case-1" }, "Freeze current evidence", "Reload evidence"],
  ["CorrectDocumentFieldForm", "correctField", { documentId: "document-1", fieldId: "field-1", fieldKey: "date_of_birth" }, "Save correction for date_of_birth", "Reload document"],
  ["RecoveryReasonForm", "cancelRun", { kind: "cancel", recordId: "run-1" }, "Cancel run", "Reload status"],
  ["RecoveryReasonForm", "withdrawReport", { kind: "withdraw", recordId: "case-1" }, "Withdraw current submission", "Reload status"],
]) {
  test(`${component} requires a refresh after an uncertain response`, async () => {
    const state = [];
    let index = 0;
    const hooks = { ...React, useContext: () => () => {}, useState: (initial) => {
      const current = index++;
      if (!(current in state)) state[current] = initial;
      return [state[current], (value) => { state[current] = value; }];
    } };
    const mocks = {
      "@/lib/case-navigation": { caseUpdatePath: (id, _queue, kind, message) => `/cases/${id}?${kind}=${encodeURIComponent(message)}` },
      "@/lib/document-upload-return": { documentUploadReturn: (id, back, notice) => `${back ?? `/cases/${id}/documents`}${notice ? `?${new URLSearchParams({ [notice.kind]: notice.message })}` : ""}` },
      "@/lib/case-note-path": { caseNotePath: (id) => `/cases/${id}` },
      react: hooks,
      "@/app/actions": { [action]: async () => ({ ok: false, uncertain: true, message: "Outcome unknown", back: props.returnPath }) },
      "@/components/SubmitButton": { SubmitButton: ({ children }) => React.createElement("button", null, children) },
      "@/components/ReportActionGuard": { ReportActionLock: {} },
    };
    const source = readFileSync(new URL(`../components/${component}.tsx`, import.meta.url), "utf8");
    const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
    const exports = {};
    new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, { exports });
    let element = exports[component](props);
    assert.ok(renderToStaticMarkup(element).includes(button));
    const previousWindow = globalThis.window;
    let navigation = "";
    globalThis.window = { location: { assign: (url) => { navigation = url; } } };
    try { await element.props.action(new FormData()); }
    finally { if (previousWindow === undefined) delete globalThis.window; else globalThis.window = previousWindow; }
    index = 0;
    element = exports[component](props);
    const html = renderToStaticMarkup(element);
    assert.ok(html.includes("Outcome unknown"));
    assert.ok(html.includes(refresh));
    assert.ok(!html.includes(`>${button}</button>`));
    if (component === "CaseStatusForm") assert.match(navigation, /\/cases\/case-1\?error=CONNECTION_ERROR/);
    if (component === "ReportEditForm") assert.equal(navigation, "");
    if (component === "UploadDocumentForm") assert.match(navigation, /\/cases\/case-1\/documents\?error=CONNECTION_ERROR/);
    if (component === "ResumeWorkflowForm") assert.match(navigation, /\/workflows\/run-1\?error=CONNECTION_ERROR/);
    if (component === "FreezeSnapshotForm") assert.match(navigation, /\/cases\/case-1\/evidence\?error=CONNECTION_ERROR/);
    if (component === "CorrectDocumentFieldForm") assert.match(navigation, /\/documents\/document-1\?error=CONNECTION_ERROR/);
    if (component === "RecoveryReasonForm" && props.kind === "cancel") assert.match(navigation, /\/workflows\/run-1\?error=CONNECTION_ERROR/);
    if (component === "RecoveryReasonForm" && props.kind === "withdraw") assert.match(navigation, /\/cases\/case-1\/report\?error=CONNECTION_ERROR/);
  });
}

test("report submission requires refresh after confirmed evidence drift", async () => {
  const state = [];
  let index = 0;
  const hooks = { ...React, useState: (initial) => {
    const current = index++;
    if (!(current in state)) state[current] = initial;
    return [state[current], (value) => { state[current] = value; }];
  } };
  const mocks = {
    react: hooks,
    "@/app/actions": { submitReport: async () => ({ ok: false, evidenceChanged: true, message: "Evidence changed" }) },
    "@/components/SubmitButton": { SubmitButton: ({ children }) => React.createElement("button", null, children) },
  };
  const source = readFileSync(new URL("../components/SubmitReportForm.tsx", import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, { exports });
  const props = { caseId: "case-1", version: 1, requestKey: "key" };
  const initial = exports.SubmitReportForm(props);
  await initial.props.action(new FormData());
  index = 0;
  const html = renderToStaticMarkup(exports.SubmitReportForm(props));
  assert.ok(html.includes("Inspect current evidence"));
  assert.ok(html.includes("Refresh report"));
  assert.ok(!html.includes("Submit version 1"));
});
