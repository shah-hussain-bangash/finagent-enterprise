"use server";

import { api, ApiRequestError } from "@/lib/api";
import type { EvidenceMatch, EvidenceSearchState } from "@/lib/evidence-search-types";

function isEvidenceMatch(value: unknown): value is EvidenceMatch {
  if (!value || typeof value !== "object") return false;
  const match = value as Record<string, unknown>;
  return typeof match.evidence_ref === "string"
    && /^ev:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(match.evidence_ref)
    && typeof match.source_type === "string" && typeof match.source_ref === "string"
    && typeof match.version_no === "number" && Number.isSafeInteger(match.version_no) && match.version_no > 0
    && typeof match.freshness === "string" && typeof match.completeness === "string"
    && (match.as_of === null || typeof match.as_of === "string")
    && typeof match.field_path === "string" && typeof match.excerpt === "string"
    && typeof match.excerpt_truncated === "boolean";
}

export async function searchEvidence(_state: EvidenceSearchState, data: FormData): Promise<EvidenceSearchState> {
  const caseId = data.get("case_id"), raw = data.get("query");
  const query = typeof raw === "string" ? raw.trim() : "";
  const source = data.get("source_type");
  const sourceTypes = ["CUSTOMER_PROFILE", "TRANSACTIONS", "KYC_DOCUMENT_LIST", "SANCTIONS_SUMMARY", "DOCUMENT_EXTRACTION"];
  if (source !== null && (typeof source !== "string" || (source !== "" && !sourceTypes.includes(source)))) return { error: "Choose a valid evidence source." };
  if (typeof caseId !== "string" || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(caseId) || query.length < 3 || query.length > 80) {
    return { error: "Enter between 3 and 80 characters for an accessible case." };
  }
  try {
    const result = await api<{ matches: EvidenceMatch[]; search_limited: boolean }>(`/api/v1/cases/${caseId}/evidence-search`, { method: "POST", json: { query, ...(source ? { source_type: source } : {}) }, preserveAuthError: true, timeoutMs: 10000 });
    if (!Array.isArray(result?.matches) || result.matches.length > 20
        || !result.matches.every(isEvidenceMatch) || typeof result.search_limited !== "boolean") {
      return { error: "The search response could not be read. Check that the portal and API are compatible." };
    }
    return { matches: result.matches, limited: result.search_limited, sourceType: source || "" };
  } catch (error) {
    if (!(error instanceof ApiRequestError)) throw error;
    if (error.code === "SESSION_EXPIRED") return { error: "Your session expired. Sign in again, then return to search.", sessionExpired: true };
    if (error.code === "RATE_LIMITED") return { error: "Too many requests. Wait before searching again." };
    return { error: "Evidence search is unavailable or you do not have access. Please try again later." };
  }
}
