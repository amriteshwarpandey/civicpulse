"use client";

import Link from "next/link";
import { useEffect } from "react";
import { RequireUser } from "@/components/session";
import { Page, Problem } from "@/components/shell";
import { api } from "@/lib/api";
import { ago, dateTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useLive } from "@/lib/live";
import { CATEGORY, photoUrl, type Report } from "@/lib/model";
import type { NotificationOut } from "@/lib/types";

export default function MinePage() {
  return (
    <RequireUser>
      <Page title="My reports">
        <Mine />
      </Page>
    </RequireUser>
  );
}

function outcome(report: Report): string {
  const kind = CATEGORY[report.chosen_category ?? report.predicted_category ?? ""]?.toLowerCase();
  switch (report.status) {
    case "linked":
      return report.match?.merged
        ? `Joined with other reports of the same ${kind ?? "fault"}, ${Math.round(report.match.metres)} m away.`
        : `You were the first to report this ${kind ?? "fault"}.`;
    case "review":
      return "A person at the city is looking at the photo, because the fault was not clear.";
    case "rejected":
      return "The city could not see a fault in this photo. Send another one from closer by.";
    default:
      return "Looking at your photo…";
  }
}

function Mine() {
  const reports = useApi<Report[]>("/reports/mine");
  const news = useApi<NotificationOut[]>("/notifications");
  const reload = reports.reload;
  const pending = reports.data?.some((report) => !["linked", "review", "rejected"].includes(report.status));
  useLive("/ws", (message) => {
    if (message.type === "incident") return;
    void reload();
    void news.reload();
  });
  // The live connection can be blocked by a proxy, so a waiting photo is also checked for.
  useEffect(() => {
    if (!pending) return;
    const timer = setInterval(() => void reload(), 2000);
    return () => clearInterval(timer);
  }, [pending, reload]);
  const unread = news.data?.some((item) => !item.read_at);

  return (
    <div className="grid gap-8">
      <Problem message={reports.error ?? news.error} />
      {news.data && news.data.length > 0 && (
        <section className="board p-5">
          <div className="flex items-baseline justify-between">
            <h2>News</h2>
            {unread && (
              <button
                className="link"
                onClick={() => void api("/notifications/read", { method: "POST" }).then(news.reload, news.reload)}
              >
                Mark all as read
              </button>
            )}
          </div>
          <ul className="mt-2 divide-y-2 divide-concrete">
            {news.data.map((item) => (
              <li key={item.id} className="flex flex-wrap justify-between gap-x-4 py-2">
                <Link className={item.read_at ? "hover:underline" : "link"} href={`/incidents/${item.incident_id}`}>
                  {item.message}
                </Link>
                <span className="text-soft">{ago(item.created_at)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section>
        {reports.data?.length === 0 && (
          <p className="board p-6">
            You have not reported anything yet.{" "}
            <Link className="link" href="/report">
              Report a fault
            </Link>{" "}
            and follow it here.
          </p>
        )}
        <ul className="grid gap-3">
          {reports.data?.map((report) => (
            <li key={report.id} className="board flex gap-4 p-3">
              <img src={photoUrl(report.image_key)} alt="" loading="lazy" className="h-24 w-32 shrink-0 rounded-md object-cover" />
              <div>
                <p className="font-bold">{outcome(report)}</p>
                <p className="text-soft">{report.note}</p>
                <p className="text-soft">
                  Sent {dateTime(report.created_at)}.{" "}
                  {report.incident_id && (
                    <Link className="link text-asphalt" href={`/incidents/${report.incident_id}`}>
                      Follow the repair
                    </Link>
                  )}
                </p>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
