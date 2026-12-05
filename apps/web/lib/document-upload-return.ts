import { safeCaseReturn } from "@/lib/case-return";

export function documentUploadReturn(caseId: string, returnPath?: string, notice?: { kind: "ok" | "error"; message: string }): string {
  const base = `/cases/${caseId}/documents`;
  const safe = safeCaseReturn(returnPath);
  const path = safe === base || safe?.startsWith(`${base}?`) ? safe : base;
  if (!notice) return path;
  const [pathname, query] = path.split("?");
  const params = new URLSearchParams(query);
  params.set(notice.kind, notice.message);
  return `${pathname}?${params}`;
}
