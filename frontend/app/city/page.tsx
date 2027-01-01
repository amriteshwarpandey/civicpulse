"use client";

import { useMemo } from "react";
import { CityMap } from "@/components/map";
import { Page, Problem } from "@/components/shell";
import { Sign } from "@/components/sign";
import { WeekChart } from "@/components/week-chart";
import { ago } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { CATEGORY, type Hotspot, type Summary } from "@/lib/model";

const RADIUS = 150;
const span = (hours: number | null) =>
  hours === null ? "No repairs yet" : hours < 48 ? `${Math.round(hours)} hours` : `${Math.round(hours / 24)} days`;

export default function CityPage() {
  const { data, error } = useApi<Summary>("/analytics/summary");
  const spots = useApi<Hotspot[]>(`/analytics/hotspots?radius_m=${RADIUS}`);
  const circles = useMemo(
    () =>
      spots.data?.map((s) => ({
        lat: s.lat,
        lon: s.lon,
        radius: RADIUS,
        label: `${s.incidents} faults, mostly ${CATEGORY[s.main_category]?.toLowerCase()}`,
      })),
    [spots.data],
  );
  return (
    <Page title="How the city is doing" wide>
      <Problem message={error ?? spots.error} />
      {data && (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-10">
          <p className="max-w-[46ch] text-2xl leading-snug">
            <strong>{data.active} faults</strong> are waiting for repair, and <strong>{data.overdue}</strong> of them are
            past their deadline. Half of all repairs take less than <strong>{span(data.median_hours_to_fix)}</strong>.
          </p>
          <div className="grid items-start gap-8 lg:grid-cols-[1.5fr_1fr]">
            <section className="board p-5">
              <h2 className="mb-3">Faults reported and fixed each week</h2>
              <WeekChart weeks={data.weeks} />
            </section>
            <section className="board p-5">
              <h2>By kind</h2>
              <table className="mt-3 w-full tabular-nums">
                <thead className="text-soft">
                  <tr>
                    <th className="pb-1 text-left font-normal">Fault</th>
                    <th className="pb-1 text-right font-normal">Waiting</th>
                    <th className="pb-1 text-right font-normal">Fixed</th>
                  </tr>
                </thead>
                <tbody>
                  {data.by_category.map((row) => (
                    <tr key={row.category} className="border-t-2 border-concrete">
                      <td className="flex items-center gap-3 py-1.5">
                        <Sign category={row.category} status="open" size={34} /> {row.label}
                      </td>
                      <td className="text-right font-bold">{row.active}</td>
                      <td className="text-right">{row.resolved}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </div>
          {spots.data && (
            <section>
              <h2>Places that keep breaking</h2>
              <p className="max-w-[65ch] text-soft">
                Three or more separate faults within {RADIUS} metres in half a year. Repairing each one again may cost
                more than finding the cause.
              </p>
              {spots.data.length === 0 ? (
                <p className="mt-4">There are none at the moment.</p>
              ) : (
                <div className="mt-4 grid gap-6 lg:grid-cols-[1fr_1.5fr]">
                  <ul className="grid content-start gap-4">
                    {spots.data.map((spot) => (
                      <li key={`${spot.lat},${spot.lon}`} className="flex items-center gap-4">
                        <Sign category={spot.main_category} status="open" />
                        <span>
                          <strong>{spot.incidents} faults</strong>, {Math.round(spot.main_share * 100)}% of them{" "}
                          {CATEGORY[spot.main_category]?.toLowerCase()}
                          <span className="block text-soft">
                            {spot.active} still waiting, the last one {ago(spot.last_at)}
                          </span>
                        </span>
                      </li>
                    ))}
                  </ul>
                  <div className="h-80 overflow-hidden rounded-[10px]">
                    <CityMap label="Map of places that keep breaking" className="h-full" start={spots.data} circles={circles} />
                  </div>
                </div>
              )}
            </section>
          )}
        </div>
      )}
    </Page>
  );
}
