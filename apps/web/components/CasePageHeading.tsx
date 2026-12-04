import Link from "next/link";
import { safeCaseQueue } from "@/lib/case-return";

export function CasePageHeading({ caseId, title, description, queue }: { caseId: string; title: string; description: string; queue?: string | null }) {
  const safeQueue = safeCaseQueue(queue);
  return (
    <header className="case-page-heading">
      <p className="portal-eyebrow">INVESTIGATION / CASE {caseId.slice(0, 8)}</p>
      <h1 id="h">{title}</h1>
      <p>{description}</p>
      <Link href={`/cases/${caseId}${safeQueue ? `?${new URLSearchParams({ queue: safeQueue })}` : ""}`}>← Case overview</Link>
    </header>
  );
}
