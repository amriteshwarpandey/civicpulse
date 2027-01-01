"use client";

import { useParams } from "next/navigation";
import { useMemo, useState } from "react";
import { CityMap } from "@/components/map";
import { Page, Problem } from "@/components/shell";
import { Sign } from "@/components/sign";
import { api } from "@/lib/api";
import { ago, dateTime, plural } from "@/lib/format";
import { useAction, useApi } from "@/lib/hooks";
import { useLive } from "@/lib/live";
import { CATEGORY, photoUrl, STATUS, type Department, type Incident, type Match } from "@/lib/model";
import type { EventOut } from "@/lib/types";

// What staff can do next. The server has the final word.
const NEXT: Record<string, { to: string; label: string; quiet?: boolean }[]> = {
  open: [
    { to: "acknowledged", label: "Accept the job" },
    { to: "in_progress", label: "Start the repair", quiet: true },
    { to: "closed", label: "Close without repair", quiet: true },
  ],
  acknowledged: [
    { to: "in_progress", label: "Start the repair" },
    { to: "closed", label: "Close without repair", quiet: true },
  ],
  in_progress: [
    { to: "resolved", label: "Mark as fixed" },
    { to: "acknowledged", label: "Pause the repair", quiet: true },
  ],
  resolved: [
    { to: "closed", label: "Close the job" },
    { to: "open", label: "Reopen", quiet: true },
  ],
  closed: [],
};

export default function IncidentPage() {
  const { id } = useParams<{ id: string }>();
  const { data: incident, error, reload } = useApi<Incident>(`/incidents/${id}`);
  useLive("/ws", (message) => {
    if (message.id === id) void reload();
  });
  return (
    <Page wide>
      <Problem message={error} />
      {incident && <Body incident={incident} reload={reload} />}
    </Page>
  );
}

function Body({ incident, reload }: { incident: Incident; reload: () => Promise<void> }) {
  const [shown, setShown] = useState(0);
  const photo = incident.photos[shown];
  const place = useMemo(() => [{ lat: incident.lat, lon: incident.lon }], [incident.lat, incident.lon]);
  const done = incident.status === "resolved" || incident.status === "closed";
  const order = incident.work_order;
  const late = order && !done && new Date(order.due_at) < new Date();

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-8 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
      <header className="flex items-center gap-5 lg:col-span-2">
        <Sign category={incident.category} status={incident.status} size={92} />
        <div>
          <h1>{CATEGORY[incident.category]}</h1>
          <p className="mt-1 text-lg text-soft">
            <strong className="text-asphalt">{STATUS[incident.status]}.</strong>{" "}
            {plural(incident.reporter_count, "person", "people")} reported it, the first {ago(incident.created_at)}.
            {order && ` ${order.department} looks after it`}
            {order && !done && (late ? `, and it was due ${ago(order.due_at)}` : `, due ${ago(order.due_at)}`)}
            {order && "."}
          </p>
        </div>
      </header>

      <div className="grid content-start gap-8">
        {photo && (
          <figure className="board overflow-hidden">
            <img src={photoUrl(photo.image_key)} alt={photo.note || "Photo of the fault"} className="aspect-[4/3] w-full object-cover" />
            <figcaption className="px-4 py-3">
              {photo.note && <p>“{photo.note}”</p>}
              <p className="text-soft">{photo.match ? joined(photo.match) : "The first photo of this fault."}</p>
            </figcaption>
            {incident.photos.length > 1 && (
              <div className="flex gap-2 overflow-x-auto px-4 pb-4 pt-1">
                {incident.photos.map((item, i) => (
                  <button
                    key={item.image_key}
                    aria-label={`Photo ${i + 1} of ${incident.photos.length}`}
                    aria-pressed={i === shown}
                    onClick={() => setShown(i)}
                    className="shrink-0 rounded-md outline-offset-2 aria-pressed:outline-3 aria-pressed:outline-gantry"
                  >
                    <img src={photoUrl(item.image_key)} alt="" loading="lazy" className="h-14 w-18 rounded-md object-cover" />
                  </button>
                ))}
              </div>
            )}
          </figure>
        )}
        <section>
          <h2>History</h2>
          <ol className="mt-3 grid gap-3 border-l-4 border-kerb pl-5">
            {[...incident.events].reverse().map((event) => (
              <li key={event.seq}>
                {describe(event)}
                <span className="block text-[0.95rem] text-soft">
                  {event.actor && `${event.actor}, `}
                  {dateTime(event.created_at)}
                </span>
              </li>
            ))}
          </ol>
        </section>
      </div>

      <div className="grid content-start gap-8">
        {(incident.can_manage || incident.can_reopen) && <Actions incident={incident} reload={reload} />}
        <section className="board p-5">
          <div className="flex items-baseline justify-between">
            <h2>Priority</h2>
            <p>
              <span className="text-3xl font-extrabold tabular-nums">{incident.priority}</span> of 100
            </p>
          </div>
          <ul className="mt-3 grid gap-3">
            {incident.priority_factors.map((factor) => (
              <li key={factor.name}>
                <p className="flex justify-between gap-3 leading-snug">
                  <span>
                    {factor.name} <span className="text-soft">({factor.detail})</span>
                  </span>
                  <span className="whitespace-nowrap tabular-nums">
                    {factor.points} <span className="text-soft">of {factor.max}</span>
                  </span>
                </p>
                {/* One scale for every bar: the track is as long as the points that can be earned. */}
                <div className="mt-1 h-2.5 rounded-r bg-concrete" style={{ width: `${(factor.max / 40) * 100}%` }}>
                  <div className="h-full rounded-r bg-asphalt" style={{ width: `${(factor.points / factor.max) * 100}%` }} />
                </div>
              </li>
            ))}
          </ul>
        </section>
        <div className="h-64 overflow-hidden rounded-[10px]">
          <CityMap label="Where the fault is" className="h-full" start={place} incidents={[incident]} />
        </div>
      </div>
    </div>
  );
}

const joined = (match: Match) =>
  `Joined automatically: taken ${Math.round(match.metres)} m from the others${
    match.similarity === null ? "" : `, and the pictures are ${Math.round(match.similarity * 100)}% alike`
  }.`;

function describe(event: EventOut): string {
  const detail = event.detail as Record<string, string>;
  switch (event.kind) {
    case "created":
      return "First report";
    case "report":
      return "Another report of the same fault";
    case "status":
      return `${STATUS[detail.to ?? ""] ?? detail.to}${detail.note ? `: “${detail.note}”` : ""}`;
    case "assigned":
      return detail.assignee ? `Given to ${detail.assignee}` : "Crew changed";
    default:
      return event.kind.replaceAll("_", " ");
  }
}

function Actions({ incident, reload }: { incident: Incident; reload: () => Promise<void> }) {
  const [note, setNote] = useState("");
  const { busy, error, run } = useAction();
  const departments = useApi<Department[]>(incident.can_manage ? "/departments" : null);
  const department = departments.data?.find((d) => d.id === incident.work_order?.department_id);
  const steps = incident.can_manage
    ? (NEXT[incident.status] ?? [])
    : [{ to: "open", label: "It is still broken", quiet: false }];
  const change = (status: string) =>
    run(async () => {
      try {
        await api(`/incidents/${incident.id}/status`, { json: { expected: incident.status, status, note } });
        setNote("");
      } finally {
        await reload(); // also after a conflict, so that the page shows what a colleague changed
      }
    });

  if (!steps.length) return null;
  return (
    <section className="board grid gap-4 p-5">
      <h2>{incident.can_manage ? "Next step" : "Is it really fixed?"}</h2>
      {incident.can_manage && incident.status !== "resolved" && department && (
        <label className="field">
          Who does the work
          <select
            disabled={busy}
            value={department.staff.find((p) => p.name === incident.work_order?.assignee)?.id ?? ""}
            onChange={(event) =>
              run(async () => {
                await api(`/incidents/${incident.id}/assignee`, { json: { assignee_id: event.target.value || null } });
                await reload();
              })
            }
          >
            <option value="">Nobody yet</option>
            {department.staff.map((person) => (
              <option key={person.id} value={person.id}>
                {person.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <label className="field">
        Note for the people who reported it
        <textarea rows={2} maxLength={500} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <Problem message={error} />
      <div className="flex flex-wrap gap-2">
        {steps.map((step) => (
          <button
            key={step.to}
            className={`button ${step.quiet ? "quiet" : ""}`}
            disabled={busy}
            onClick={() => void change(step.to)}
          >
            {step.label}
          </button>
        ))}
      </div>
    </section>
  );
}
