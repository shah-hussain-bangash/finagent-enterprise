"use server";

import { api, ApiRequestError } from "@/lib/api";
import type { NoteSearchItem, NoteSearchState } from "@/lib/case-note-search-types";

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
function validItem(value: unknown): value is NoteSearchItem {
  if (!value || typeof value !== "object") return false;
  const item = value as Record<string, unknown>;
  return typeof item.note_id === "string" && uuid.test(item.note_id)
    && typeof item.author_id === "string" && uuid.test(item.author_id)
    && typeof item.body === "string" && typeof item.created_at === "string";
}

export async function searchCaseNotes(_state: NoteSearchState, data: FormData): Promise<NoteSearchState> {
  const caseId = data.get("case_id"), raw = data.get("query");
  const query = typeof raw === "string" ? raw.trim() : "";
  if (typeof caseId !== "string" || !uuid.test(caseId) || query.length < 3 || query.length > 80)
    return { error: "Enter between 3 and 80 characters for an accessible case." };
  try {
    const result = await api<{ items: NoteSearchItem[]; limited: boolean }>(`/api/v1/cases/${caseId}/notes/search`, { method: "POST", json: { query }, preserveAuthError: true, timeoutMs: 10000 });
    if (!Array.isArray(result?.items) || result.items.length > 20 || !result.items.every(validItem) || typeof result.limited !== "boolean")
      return { error: "The search response could not be read. Check that the portal and API are compatible." };
    return { items: result.items, limited: result.limited, searchedQuery: query };
  } catch (error) {
    if (!(error instanceof ApiRequestError)) throw error;
    if (error.code === "SESSION_EXPIRED") return { error: "Your session expired. Sign in again, then search again.", sessionExpired: true };
    if (error.code === "RATE_LIMITED") return { error: "Too many requests. Wait before searching again." };
    return { error: "Note search is unavailable or you do not have access. Try again later." };
  }
}
