import { safeCaseQueue } from "@/lib/case-return";

export function caseNotePath(caseId: string, queue?: string | null, position?: { key: "notes_focus" | "notes_before"; id: string }, refresh?: number): string {
  const safeQueue = safeCaseQueue(queue);
  const params = new URLSearchParams({ ...(position ? { [position.key]: position.id } : {}), ...(safeQueue ? { queue: safeQueue } : {}), ...(refresh ? { notes_refresh: String(refresh) } : {}) });
  return `/cases/${caseId}${params.size ? `?${params}` : ""}`;
}
