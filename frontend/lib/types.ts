// Generated from the backend's OpenAPI document. Do not edit by hand.

export type AssignIn = {
  assignee_id: string | null;
};

export type EventOut = {
  seq: number;
  kind: string;
  actor: string | null;
  detail: Record<string, unknown>;
  created_at: string;
};

export type IncidentDetail = {
  id: string;
  category: string;
  status: string;
  lat: number;
  lon: number;
  priority: number;
  report_count: number;
  created_at: string;
  last_reported_at: string;
  reporter_count: number;
  priority_factors: Record<string, unknown>[];
  resolved_at: string | null;
  work_order: WorkOrderOut | null;
  photos: PhotoOut[];
  events: EventOut[];
  can_manage: boolean;
  can_reopen: boolean;
};

export type IncidentRow = {
  id: string;
  category: string;
  status: string;
  lat: number;
  lon: number;
  priority: number;
  report_count: number;
  created_at: string;
  last_reported_at: string;
};

export type LoginIn = {
  email: string;
  password: string;
};

export type NotificationOut = {
  id: string;
  incident_id: string;
  message: string;
  created_at: string;
  read_at: string | null;
};

export type PhotoOut = {
  image_key: string;
  note: string;
  match: Record<string, unknown> | null;
  created_at: string;
};

export type RegisterIn = {
  email: string;
  name: string;
  password: string;
};

export type ReportOut = {
  id: string;
  status: string;
  incident_id: string | null;
  image_key: string;
  note: string;
  lat: number;
  lon: number;
  chosen_category: string | null;
  predicted_category: string | null;
  confidence: number | null;
  match: Record<string, unknown> | null;
  created_at: string;
};

export type ReviewIn = {
  category: "manhole" | "water_leak" | "pothole" | "streetlight" | "garbage" | null;
};

export type RoleIn = {
  role: "citizen" | "staff" | "admin";
  department_id?: string | null;
};

export type SessionOut = {
  access_token: string;
  token_type?: string;
  user: UserOut;
};

export type StatusIn = {
  expected: "open" | "acknowledged" | "in_progress" | "resolved" | "closed";
  status: "open" | "acknowledged" | "in_progress" | "resolved" | "closed";
  note?: string;
};

export type UserOut = {
  id: string;
  email: string;
  name: string;
  role: string;
};

export type WorkOrderOut = {
  department: string;
  department_id: string;
  assignee: string | null;
  due_at: string;
};
