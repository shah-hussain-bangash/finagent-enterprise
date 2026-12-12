import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import ts from "typescript";

const require = createRequire(import.meta.url);
const caseId = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const itemId = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
class ApiRequestError extends Error { constructor(code) { super(code); this.code = code; } }
function action(api) {
  const source = readFileSync(new URL("../app/workspace/evidence-briefing/search-action.ts", import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((id) => id === "@/lib/api" ? {api, ApiRequestError} : require(id), exports, {exports});
  return exports.searchEvidence;
}
function form() { const data = new FormData(); data.set("case_id", caseId); data.set("query", "sample"); return data; }
const valid = { evidence_ref: `ev:${itemId}`, source_type: "DOCUMENT_EXTRACTION", source_ref: "doc", version_no: 1,
  freshness: "UNKNOWN", completeness: "INCOMPLETE", as_of: null, field_path: "content.text", excerpt: "sample", excerpt_truncated: false };

test("returns bounded, valid evidence search results", async () => {
  const result = await action(async () => ({matches: [valid], search_limited: false}))({}, form());
  assert.deepEqual(result.matches, [valid]);
  assert.equal(result.limited, false);
});

test("sends an approved source filter with the search", async () => {
  const data = form();
  data.set("source_type", "TRANSACTIONS");
  let request;
  const result = await action(async (_path, options) => {
    request = options.json;
    return { matches: [valid], search_limited: false };
  })({}, data);
  assert.deepEqual(request, { query: "sample", source_type: "TRANSACTIONS" });
  assert.deepEqual(result.matches, [valid]);
});

test("rejects an invalid source filter without calling the API", async () => {
  const data = form();
  data.set("source_type", "NOT_A_SOURCE");
  let called = false;
  const result = await action(async () => { called = true; })({}, data);
  assert.equal(called, false);
  assert.match(result.error, /valid evidence source/);
});

test("rejects malformed or over-limit search results without displaying partial data", async () => {
  for (const matches of [[null], [{...valid, evidence_ref: "ev:not-an-id"}], Array(21).fill(valid)]) {
    const result = await action(async () => ({matches, search_limited: false}))({}, form());
    assert.match(result.error, /response could not be read/);
    assert.equal(result.matches, undefined);
  }
});

test("preserves session-expiry recovery without exposing search content", async () => {
  const result = await action(async () => { throw new ApiRequestError("SESSION_EXPIRED"); })({}, form());
  assert.equal(result.sessionExpired, true);
  assert.ok(!result.error.includes("sample"));
});
