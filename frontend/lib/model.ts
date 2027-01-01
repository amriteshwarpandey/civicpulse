import type { IncidentDetail, PhotoOut, ReportOut } from "./types";

export type Match = { score: number; metres: number; similarity: number | null; merged: boolean };
export type Factor = { name: string; points: number; max: number; detail: string };
export type Incident = Omit<IncidentDetail, "priority_factors" | "photos"> & {
  priority_factors: Factor[];
  photos: (Omit<PhotoOut, "match"> & { match: Match | null })[];
};
export type Report = Omit<ReportOut, "match"> & { match: Match | null };
export type Categories = { automatic: boolean; categories: { id: string; label: string }[] };
export type Department = {
  id: string;
  name: string;
  categories: string[];
  mine: boolean;
  staff: { id: string; name: string }[];
};
export type Summary = {
  active: number;
  overdue: number;
  median_hours_to_fix: number | null;
  reports: number;
  by_category: { category: string; label: string; active: number; resolved: number }[];
  weeks: { week_ending: string; opened: number; fixed: number }[];
};
export type Hotspot = {
  lat: number;
  lon: number;
  incidents: number;
  active: number;
  main_category: string;
  main_share: number;
  last_at: string;
};
export type Person = { id: string; name: string; email: string; role: string; department_id: string | null };

export const CATEGORY: Record<string, string> = {
  manhole: "Open manhole",
  water_leak: "Water leak",
  pothole: "Damaged road",
  streetlight: "Broken streetlight",
  garbage: "Overflowing bin",
};
export const STATUS: Record<string, string> = {
  open: "Reported",
  acknowledged: "Accepted",
  in_progress: "Being repaired",
  resolved: "Fixed",
  closed: "Closed",
};
export const photoUrl = (key: string) => `/api/v1/media/${key}`;
