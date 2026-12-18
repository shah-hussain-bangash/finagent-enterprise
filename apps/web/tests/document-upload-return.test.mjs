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
const returns = load("../lib/case-return.ts");
const { documentUploadReturn } = load("../lib/document-upload-return.ts", { "@/lib/case-return": returns });
const id = "bf69eaa7-86f5-428f-8e1d-bfa2c57420fd";

test("upload success and uncertain outcome retain document and inbox filters", () => {
  const queue = "/alerts/inbox?status=ASSIGNED";
  const path = `/cases/${id}/documents?${new URLSearchParams({ status: "PARSED", queue })}`;
  for (const kind of ["ok", "error"]) {
    const result = new URL(documentUploadReturn(id, path, { kind, message: "Example notice" }), "http://localhost");
    assert.equal(result.pathname, `/cases/${id}/documents`);
    assert.equal(result.searchParams.get("status"), "PARSED");
    assert.equal(result.searchParams.get("queue"), queue);
    assert.equal(result.searchParams.get(kind), "Example notice");
  }
  assert.equal(documentUploadReturn(id, path), path);
});

test("upload return rejects external, malformed and other-case paths", () => {
  const otherId = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
  for (const path of ["//example.com", `/cases/${otherId}/documents`, `/cases/${id}/documents?next=https://example.com`]) {
    assert.equal(documentUploadReturn(id, path), `/cases/${id}/documents`);
  }
});
