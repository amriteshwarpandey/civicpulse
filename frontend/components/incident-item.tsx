import Link from "next/link";
import { ago, plural } from "@/lib/format";
import { CATEGORY, STATUS } from "@/lib/model";
import type { IncidentRow } from "@/lib/types";
import { Sign } from "./sign";

export function IncidentItem({ incident }: { incident: IncidentRow }) {
  return (
    <Link href={`/incidents/${incident.id}`} className="flex items-center gap-4 rounded-md px-3 py-2.5 hover:bg-concrete">
      <Sign category={incident.category} status={incident.status} />
      <span className="grow leading-snug">
        <span className="block font-bold">{CATEGORY[incident.category]}</span>
        <span className="text-[0.95rem] text-soft">
          {STATUS[incident.status]}, {plural(incident.report_count, "report")}, first {ago(incident.created_at)}
        </span>
      </span>
      <span className="text-right leading-none" title="Priority, out of 100">
        <span className="text-2xl font-extrabold tabular-nums">{incident.priority}</span>
        <span className="sr-only"> priority</span>
      </span>
    </Link>
  );
}
