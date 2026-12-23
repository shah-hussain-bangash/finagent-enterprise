import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

function load(path, dependencies = {}) {
  const source = readFileSync(new URL(path, import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => dependencies[id], exports, { exports });
  return exports;
}
const safe = load("../lib/case-return.ts");
const { caseNotePath } = load("../lib/case-note-path.ts", { "@/lib/case-return": safe });
const id = "bf69eaa7-86f5-428f-8e1d-bfa2c57420fd";

test("note history and refresh links retain validated alert filters", () => {
  const queue = "/alerts/inbox?status=ASSIGNED";
  const position = { key: "notes_focus", id };
  const path = caseNotePath(id, queue, position);
  assert.equal(safe.safeCaseReturn(path), path);
  const refreshed = new URL(caseNotePath(id, queue, undefined, 123), "http://localhost");
  assert.equal(refreshed.searchParams.get("queue"), queue);
  assert.equal(refreshed.searchParams.get("notes_refresh"), "123");
  assert.equal(caseNotePath(id, "//example.com"), `/cases/${id}`);
});
