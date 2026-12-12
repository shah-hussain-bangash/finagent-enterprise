import { CasePageHeading } from "@/components/CasePageHeading";
import { AuditTable, type AuditEvent } from "@/components/AuditTable";
import { ErrorState, Tabs } from "@/components/ui";
import { load } from "@/lib/api";
import { requireSession } from "@/lib/session";
import { safeCaseQueue } from "@/lib/case-return";

export default async function CaseAudit({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const queue = safeCaseQueue((await searchParams).queue);
  const returnPath = `/cases/${id}/audit${queue ? `?${new URLSearchParams({ queue })}` : ""}`;
  await requireSession(returnPath);
  const { data, error } = await load<{ items: AuditEvent[] }>(`/api/v1/cases/${id}/activity`, returnPath);
  return (
    <section className="case-journey" aria-labelledby="h">
      <CasePageHeading caseId={id} title="Case audit history" description="Review recorded activity and decisions for this case." queue={queue} />
      <Tabs caseId={id} active="/audit" queue={queue} />
      {error ? <ErrorState error={error} what="Audit history" /> : null}
      {data ? <AuditTable items={data.items} /> : null}
    </section>
  );
}
