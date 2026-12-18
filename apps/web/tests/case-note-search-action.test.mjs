import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import ts from "typescript";

const require = createRequire(import.meta.url);
const caseId = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const noteId = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
class ApiRequestError extends Error { constructor(code) { super(code); this.code = code; } }
function action(api) {
  const source = readFileSync(new URL("../app/cases/[id]/note-search-action.ts", import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => id === "@/lib/api" ? {api, ApiRequestError} : require(id), exports, {exports});
  return exports.searchCaseNotes;
}
function form(query = "  sample  ") { const data = new FormData(); data.set("case_id", caseId); data.set("query", query); return data; }
const note = { note_id: noteId, body: "sample note", author_id: caseId, created_at: "2026-12-01T00:00:00Z" };

test("searches the selected case using a request body", async () => {
  let request;
  const result = await action(async (path, options) => { request = {path, options}; return {items: [note], limited: false}; })({}, form());
  assert.equal(request.path, `/api/v1/cases/${caseId}/notes/search`);
  assert.equal(request.options.method, "POST");
  assert.deepEqual(request.options.json, {query: "sample"});
  assert.deepEqual(result.items, [note]);
});

test("rejects invalid input before calling the API", async () => {
  let called = false;
  const result = await action(async () => { called = true; })({}, form("ab"));
  assert.equal(called, false);
  assert.match(result.error, /3 and 80/);
});

test("does not display malformed or excessive results", async () => {
  for (const items of [[null], [{...note, note_id: "invalid"}], Array(21).fill(note)]) {
    const result = await action(async () => ({items, limited: false}))({}, form());
    assert.match(result.error, /response could not be read/);
    assert.equal(result.items, undefined);
  }
});

test("offers session recovery without exposing the search", async () => {
  const result = await action(async () => { throw new ApiRequestError("SESSION_EXPIRED"); })({}, form());
  assert.equal(result.sessionExpired, true);
  assert.ok(!result.error.includes("sample"));
});
