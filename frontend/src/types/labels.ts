import type { Algorithm, Category, IncidentStatus, Priority, RType, ResourceState } from "./api";

export const PRIORITY_LABEL: Record<Priority, string> = {
  super_emergency: "Super-emergency",
  emergency: "Emergency",
  less_urgent: "Less urgent",
};
export const PRIORITY_COLOR: Record<Priority, string> = {
  super_emergency: "#f43f5e",
  emergency: "#f59e0b",
  less_urgent: "#38bdf8",
};
export const PRIORITIES: Priority[] = ["super_emergency", "emergency", "less_urgent"];

export const CATEGORY_LABEL: Record<Category, string> = {
  medical: "Medical",
  fire: "Fire",
  road_accident: "Road accident",
  flood: "Flood / waterlogging",
  manhole: "Open manhole",
  earthquake: "Earthquake",
};
export const CATEGORIES = Object.keys(CATEGORY_LABEL) as Category[];

export const RTYPE_LABEL: Record<RType, string> = { ambulance: "Ambulance", fire: "Fire unit", rescue: "Rescue team" };
export const RTYPE_COLOR: Record<RType, string> = { ambulance: "#2dd4bf", fire: "#fb7185", rescue: "#a78bfa" };

export const STATUS_LABEL: Record<IncidentStatus, string> = {
  open: "Open", allocated: "Allocated", partial: "Partial", unallocated: "Unallocated", closed: "Closed",
};
export const STATE_LABEL: Record<ResourceState, string> = {
  available: "Available", assigned: "Assigned", en_route: "En route", on_scene: "On scene",
  returning: "Returning", unavailable: "Unavailable",
};
export const RESOURCE_STATES = Object.keys(STATE_LABEL) as ResourceState[];

export const ALGO_LABEL: Record<Algorithm, string> = {
  backtracking: "Backtracking (FC)",
  cbj: "Conflict-Directed Backjumping",
  min_conflicts: "Min-Conflicts",
};
export const ALGO_SHORT: Record<Algorithm, string> = { backtracking: "BT", cbj: "CBJ", min_conflicts: "MC" };
// Validated categorical slots 1-3 (dataviz reference dark steps; all-pairs CVD ΔE ≥ 9.4 on #0b111b)
export const ALGO_COLOR: Record<Algorithm, string> = { backtracking: "#3987e5", cbj: "#d95926", min_conflicts: "#199e70" };
export const ALGORITHMS: Algorithm[] = ["backtracking", "cbj", "min_conflicts"];

export const fmt = {
  n: (v: number | null | undefined, d = 0) =>
    v === null || v === undefined || Number.isNaN(v) ? "—" : v.toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: d }),
  ms: (v: number | null | undefined) =>
    v === null || v === undefined ? "—" : v >= 1000 ? `${(v / 1000).toFixed(2)} s` : `${v.toFixed(1)} ms`,
  min: (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v.toFixed(1)} min`),
  simTime: (m: number) => `T+${Math.floor(m / 60)}:${String(Math.round(m % 60)).padStart(2, "0")}`,
};
