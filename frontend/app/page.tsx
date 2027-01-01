"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { IncidentItem } from "@/components/incident-item";
import { CityMap } from "@/components/map";
import { Problem } from "@/components/shell";
import { plural } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useLive } from "@/lib/live";
import { CATEGORY } from "@/lib/model";
import type { IncidentRow } from "@/lib/types";

export default function MapPage() {
  const router = useRouter();
  const all = useApi<IncidentRow[]>("/incidents?limit=1000");
  const [bbox, setBbox] = useState("");
  const [category, setCategory] = useState("");
  const [fixed, setFixed] = useState(true);
  const [near, setNear] = useState<{ lat: number; lon: number }>();
  const [hint, setHint] = useState<string>();

  const query = new URLSearchParams({ limit: "500", ...(bbox && { bbox }), ...(category && { category }) });
  const view = useApi<IncidentRow[]>(bbox ? `/incidents?${query}` : null, { keep: true });
  useLive("/ws", (message) => {
    if (message.type === "incident") void view.reload();
  });
  useEffect(() => {
    document.title = "CivicPulse";
  }, []);

  const shown = useMemo(
    () => (view.data ?? all.data ?? []).filter((i) => fixed || i.status !== "resolved"),
    [view.data, all.data, fixed],
  );
  const active = shown.filter((i) => i.status !== "resolved").length;

  return (
    <main className="grid grow lg:h-[calc(100dvh-4.75rem)] lg:grid-cols-[26rem_1fr]">
      <h1 className="sr-only">Faults in the city</h1>
      <div className="h-[46dvh] lg:order-2 lg:h-auto">
        {all.data && (
          <CityMap
            label="Map of reported faults"
            className="h-full"
            start={all.data}
            incidents={shown}
            focus={near}
            onMove={setBbox}
            onChoose={(id) => router.push(`/incidents/${id}`)}
          />
        )}
      </div>
      <section className="flex min-h-0 flex-col bg-white lg:order-1">
        <div className="grid gap-3 border-b-2 border-concrete p-4">
          <h2 aria-live="polite">{all.data ? `${plural(active, "fault")} to fix on this map` : "Loading the map…"}</h2>
          <p className="hint -mt-2">Most urgent first. The number is the priority, out of 100.</p>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <select
              aria-label="Kind of fault"
              className="rounded-md border-2 border-kerb bg-white px-2 pb-1 pt-1.5"
              value={category}
              onChange={(event) => setCategory(event.target.value)}
            >
              <option value="">Every kind</option>
              {Object.entries(CATEGORY).map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={fixed} onChange={(event) => setFixed(event.target.checked)} />
              Show fixed
            </label>
            <button
              className="link ml-auto"
              onClick={() =>
                navigator.geolocation.getCurrentPosition(
                  ({ coords }) => setNear({ lat: coords.latitude, lon: coords.longitude }),
                  () => setHint("Your browser did not share your location. Move the map by hand."),
                )
              }
            >
              Near me
            </button>
          </div>
          <Problem message={all.error ?? view.error ?? hint} />
        </div>
        <ul className="overflow-y-auto p-2">
          {shown.map((incident) => (
            <li key={incident.id}>
              <IncidentItem incident={incident} />
            </li>
          ))}
          {view.data && shown.length === 0 && (
            <li className="p-4 text-soft">Nothing is reported here. Zoom out, or report the first fault.</li>
          )}
        </ul>
      </section>
    </main>
  );
}
