"use client";

import { useState } from "react";
import type { Summary } from "@/lib/model";

const SERIES = [
  { key: "opened", label: "Reported", color: "#c2410c" },
  { key: "fixed", label: "Fixed", color: "#1667a8" },
] as const;
const [W, H, LEFT, BOTTOM] = [640, 240, 28, 26];

const day = (iso: string) => new Date(iso).toLocaleDateString("en", { day: "numeric", month: "short" });

export function WeekChart({ weeks }: { weeks: Summary["weeks"] }) {
  const [over, setOver] = useState<number>();
  const most = Math.max(4, ...weeks.flatMap((w) => [w.opened, w.fixed]));
  const step = Math.ceil(most / 4);
  const top = step * 4;
  const y = (value: number) => 10 + (H - BOTTOM - 10) * (1 - value / top);
  const slot = (W - LEFT) / weeks.length;
  const bar = Math.min(24, slot / 2 - 8);
  const active = over === undefined ? undefined : weeks[over];

  return (
    <figure>
      <ul className="flex gap-5" aria-hidden="true">
        {SERIES.map((s) => (
          <li key={s.key} className="flex items-center gap-2">
            <span className="size-3 rounded-sm" style={{ background: s.color }} /> {s.label}
          </li>
        ))}
      </ul>
      <div className="relative mt-2">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" aria-hidden="true" onPointerLeave={() => setOver(undefined)}>
          {[0, 1, 2, 3, 4].map((i) => (
            <g key={i}>
              <line x1={LEFT} x2={W} y1={y(i * step)} y2={y(i * step)} stroke={i ? "#e3e6e7" : "#9aa1a5"} />
              <text x={LEFT - 8} y={y(i * step) + 4} textAnchor="end" fontSize="13" fill="#545c61">
                {i * step}
              </text>
            </g>
          ))}
          {weeks.map((week, i) => {
            const middle = LEFT + slot * (i + 0.5);
            return (
              <g key={week.week_ending} onPointerEnter={() => setOver(i)}>
                <rect x={LEFT + slot * i} y="0" width={slot} height={H} fill={over === i ? "#24282b0d" : "transparent"} />
                {SERIES.map((s, n) => {
                  const [x, h] = [n ? middle + 1 : middle - bar - 1, y(0) - y(week[s.key])];
                  const r = Math.min(4, h);
                  return (
                    h > 0 && (
                      <path
                        key={s.key}
                        fill={s.color}
                        d={`M${x} ${y(0)}v${r - h}q0-${r} ${r}-${r}h${bar - 2 * r}q${r} 0 ${r} ${r}v${h - r}z`}
                      />
                    )
                  );
                })}
                <text x={middle} y={H - 6} textAnchor="middle" fontSize="13" fill="#545c61">
                  {day(week.week_ending)}
                </text>
              </g>
            );
          })}
        </svg>
        {active && (
          <p
            className="pointer-events-none absolute top-0 -translate-x-1/2 rounded-md bg-asphalt px-3 py-2 text-[0.95rem] leading-snug text-white"
            style={{ left: `${Math.min(85, Math.max(15, ((LEFT + slot * (over! + 0.5)) / W) * 100))}%` }}
          >
            Week to {day(active.week_ending)}: {active.opened} reported, {active.fixed} fixed
          </p>
        )}
      </div>
      <details className="mt-2">
        <summary className="link w-fit cursor-pointer">Show as a table</summary>
        <table className="mt-2 w-full max-w-sm text-left tabular-nums">
          <thead>
            <tr>
              <th>Week to</th>
              <th>Reported</th>
              <th>Fixed</th>
            </tr>
          </thead>
          <tbody>
            {weeks.map((week) => (
              <tr key={week.week_ending}>
                <td>{day(week.week_ending)}</td>
                <td>{week.opened}</td>
                <td>{week.fixed}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
