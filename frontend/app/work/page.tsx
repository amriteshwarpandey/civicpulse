"use client";

import { useState } from "react";
import { IncidentItem } from "@/components/incident-item";
import { RequireUser, useSession } from "@/components/session";
import { Page, Problem } from "@/components/shell";
import { api } from "@/lib/api";
import { ago, plural } from "@/lib/format";
import { useAction, useApi } from "@/lib/hooks";
import { useLive } from "@/lib/live";
import { CATEGORY, photoUrl, type Department, type Report } from "@/lib/model";
import type { IncidentRow } from "@/lib/types";

export default function WorkPage() {
  return (
    <RequireUser>
      <Page title="Work list" wide>
        <Work />
      </Page>
    </RequireUser>
  );
}

function Work() {
  const { user } = useSession();
  const departments = useApi<Department[]>("/departments");
  const [picked, setPicked] = useState<string>();
  const department = picked ?? departments.data?.find((d) => d.mine)?.id ?? "";
  const jobs = useApi<IncidentRow[]>(
    departments.data ? `/incidents?limit=500${department && `&department_id=${department}`}` : null,
  );
  const queue = useApi<Report[]>("/reports/review");
  useLive("/ws", () => {
    void jobs.reload();
    void queue.reload();
  });
  const columns: [string, string[]][] = [
    ["Reported", ["open"]],
    ["Accepted", ["acknowledged"]],
    ["Being repaired", ["in_progress"]],
  ];

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-10">
      <Problem message={departments.error ?? jobs.error ?? queue.error} />
      {queue.data && queue.data.length > 0 && (
        <section>
          <h2>{plural(queue.data.length, "photo")} to sort by hand</h2>
          <p className="text-soft">The fault was not clear enough to send to a department automatically.</p>
          <ul className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {queue.data.map((report) => (
              <Review key={report.id} report={report} done={queue.reload} />
            ))}
          </ul>
        </section>
      )}
      <section>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
          <h2>Jobs, most urgent first</h2>
          <label className="flex items-center gap-2">
            Department
            <select
              className="rounded-md border-2 border-kerb bg-white px-2 pb-1 pt-1.5"
              value={department}
              onChange={(event) => setPicked(event.target.value)}
            >
              <option value="">All</option>
              {departments.data?.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                  {d.mine && user?.role === "staff" ? " (yours)" : ""}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="grid items-start gap-4 lg:grid-cols-3">
          {columns.map(([title, statuses]) => {
            const items = jobs.data?.filter((job) => statuses.includes(job.status)) ?? [];
            return (
              <div key={title} className="board p-2">
                <h3 className="px-3 pb-1 pt-2 font-bold">
                  {title} <span className="font-normal text-soft">({items.length})</span>
                </h3>
                {items.map((incident) => (
                  <IncidentItem key={incident.id} incident={incident} />
                ))}
                {jobs.data && items.length === 0 && <p className="px-3 pb-3 text-soft">Nothing here.</p>}
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}

function Review({ report, done }: { report: Report; done: () => Promise<void> }) {
  const [category, setCategory] = useState(report.predicted_category ?? "");
  const { busy, error, run } = useAction();
  const decide = (value: string | null) =>
    run(async () => {
      await api(`/reports/${report.id}/review`, { json: { category: value } });
      await done();
    });
  return (
    <li className="board overflow-hidden">
      <img src={photoUrl(report.image_key)} alt={report.note || "Photo to sort"} className="aspect-[4/3] w-full object-cover" />
      <div className="grid gap-3 p-4">
        {report.note && <p>“{report.note}”</p>}
        <p className="text-soft">
          Sent {ago(report.created_at)}.
          {report.predicted_category &&
            ` Best guess: ${CATEGORY[report.predicted_category]?.toLowerCase()}, ${Math.round((report.confidence ?? 0) * 100)}% sure.`}
        </p>
        <select
          aria-label="What is broken"
          className="rounded-md border-2 border-kerb px-2 pb-1 pt-1.5"
          value={category}
          onChange={(event) => setCategory(event.target.value)}
        >
          <option value="">Choose what is broken</option>
          {Object.entries(CATEGORY).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
        <Problem message={error} />
        <div className="flex flex-wrap gap-2">
          <button className="button" disabled={busy || !category} onClick={() => void decide(category)}>
            Send to department
          </button>
          <button className="button quiet" disabled={busy} onClick={() => void decide(null)}>
            Not a fault
          </button>
        </div>
      </div>
    </li>
  );
}
