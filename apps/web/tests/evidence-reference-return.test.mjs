import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);
const source = readFileSync(new URL("../components/EvidenceReference.tsx", import.meta.url), "utf8");
const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
const exports = {};
const mocks = {
  "next/link": { __esModule: true, default: ({ href, children }) => React.createElement("a", { href }, children) },
  "@/lib/case-return": { safeCaseQueue: (q) => q === "/alerts/inbox?status=ASSIGNED" ? q : null },
};
new Function("require", "exports", "module", code)((id) => id in mocks ? mocks[id] : require(id), exports, { exports });

test("report evidence references retain selected item and validated inbox context", () => {
  const id = "bf69eaa7-86f5-428f-8e1d-bfa2c57420fd";
  const props = { reference: `ev:${id}`, caseId: id, snapshotId: id, queue: "/alerts/inbox?status=ASSIGNED" };
  const html = renderToStaticMarkup(React.createElement(exports.EvidenceReference, props));
  assert.ok(html.includes(`item=${id}&amp;queue=%2Falerts%2Finbox%3Fstatus%3DASSIGNED#evidence-${id}`));
  const unsafe = renderToStaticMarkup(React.createElement(exports.EvidenceReference, { ...props, queue: "//example.com" }));
  assert.ok(!unsafe.includes("queue="));
});
