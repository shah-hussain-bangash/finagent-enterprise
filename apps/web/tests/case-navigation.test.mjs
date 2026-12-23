import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

function moduleFrom(path, dependencies = {}) {
  const source = readFileSync(new URL(path, import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
  const exports = {};
  new Function("require", "exports", "module", code)((name) => dependencies[name], exports, { exports });
  return exports;
}

const returnHelpers = moduleFrom("../lib/case-return.ts");
const { caseUpdatePath } = moduleFrom("../lib/case-navigation.ts", { "@/lib/case-return": returnHelpers });

test("case updates retain only validated alert inbox filters", () => {
  const inbox = "/alerts/inbox?status=ASSIGNED&priority=HIGH";
  const result = new URL(caseUpdatePath("case-1", inbox, "ok", "Saved"), "http://localhost");
  assert.equal(result.searchParams.get("queue"), inbox);
  const unsafe = new URL(caseUpdatePath("case-1", "//example.com", "ok", "Saved"), "http://localhost");
  assert.equal(unsafe.searchParams.has("queue"), false);
});
