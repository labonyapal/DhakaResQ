import L from "leaflet";
import { useEffect, useMemo, type ReactNode } from "react";
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import {
  OVERLAY, ROAD_CATEGORIES, ROAD_STYLE, baseCond, categorize, distToPolyline, type RoadCategory,
} from "../features/assignment3/a3model";
import type { EdgeRecord, LatLng, RoadEdge } from "../types/a3";

const MAJOR = new Set(["motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link"]);

export interface AdversarialMapProps {
  roads?: RoadEdge[];
  overrides?: Map<number, EdgeRecord>;
  layer: "actual" | "reported";
  source?: LatLng | null;
  target?: LatLng | null;
  vehicle?: LatLng | null;
  plan?: LatLng[] | null;
  alternatives?: LatLng[][];
  driven?: LatLng[][];
  baseline?: LatLng[] | null;
  initialPlan?: LatLng[] | null;
  disrupted?: { coords: LatLng[][]; misleading: boolean; label: string }[];
  selectedEdge?: number | null;
  onEdgeClick?: (edgeId: number | null) => void;
  pickMode?: "source" | "target" | null;
  onPick?: (lat: number, lon: number) => void;
  fitKey?: string;
  className?: string;
  /** Extra map layers (rendered inside the map, above everything else). Optional. */
  children?: ReactNode;
}

function Fit({ points, fitKey }: { points: LatLng[]; fitKey?: string }) {
  const map = useMap();
  useEffect(() => {
    if (points.length > 1) map.fitBounds(L.latLngBounds(points), { padding: [30, 30], maxZoom: 16 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fitKey]);
  return null;
}

function Clicks({ roads, pickMode, onPick, onEdgeClick }: {
  roads?: RoadEdge[]; pickMode?: "source" | "target" | null;
  onPick?: (lat: number, lon: number) => void; onEdgeClick?: (id: number | null) => void;
}) {
  const map = useMapEvents({
    click: (ev) => {
      const p: LatLng = [ev.latlng.lat, ev.latlng.lng];
      if (pickMode && onPick) return onPick(p[0], p[1]);
      if (!roads || !onEdgeClick) return;
      // tolerance ≈ 12 screen pixels at the current zoom
      const m = 12 * (360 / (256 * 2 ** map.getZoom()));
      let best: number | null = null, bestD = m * m;
      for (const e of roads) {
        const d = distToPolyline(p, e.coords);
        if (d < bestD) { bestD = d; best = e.id; }
      }
      onEdgeClick(best);
    },
  });
  return null;
}

export default function AdversarialMap(p: AdversarialMapProps) {
  const groups = useMemo(() => {
    const g: Record<string, LatLng[][]> = {};
    const mis: LatLng[][] = [];
    for (const e of p.roads ?? []) {
      const o = p.overrides?.get(e.id);
      const cond = o ? (p.layer === "actual" ? o.actual : o.reported) : baseCond(e);
      const cat = categorize(cond);
      const key = `${cat}|${MAJOR.has(e.cls) ? 1 : 0}`;
      (g[key] ??= []).push(e.coords);
      if (o && o.misreported.length) mis.push(e.coords);
    }
    return { g, mis };
  }, [p.roads, p.overrides, p.layer]);

  const selected = useMemo(() => (p.roads ?? []).find((e) => e.id === p.selectedEdge), [p.roads, p.selectedEdge]);
  const fitPts = useMemo(() => {
    const pts: LatLng[] = [];
    if (p.source) pts.push(p.source);
    if (p.target) pts.push(p.target);
    for (const c of p.plan ?? []) pts.push(c);
    return pts;
  }, [p.source, p.target, p.plan]);

  return (
    <MapContainer center={p.source ?? [23.765, 90.4]} zoom={14} minZoom={11} maxZoom={18}
      className={p.className ?? "h-full w-full"} preferCanvas>
      <TileLayer className="tiles-dim"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · road attributes SIMULATED'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
      <Fit points={fitPts} fitKey={p.fitKey} />
      <Clicks roads={p.roads} pickMode={p.pickMode} onPick={p.onPick} onEdgeClick={p.onEdgeClick} />

      {ROAD_CATEGORIES.flatMap((cat: RoadCategory) => [0, 1].map((major) => {
        const lines = groups.g[`${cat}|${major}`];
        if (!lines?.length) return null;
        return (
          <Polyline key={`${cat}${major}`} positions={lines} interactive={false}
            pathOptions={{
              color: ROAD_STYLE[cat].color, weight: (major ? 3 : 1.6) + (cat === "blocked" ? 2 : 0),
              opacity: cat === "normal" ? 0.55 : 0.9, dashArray: cat === "blocked" ? "4 4" : undefined,
            }} />
        );
      }))}
      {groups.mis.length > 0 && (
        <Polyline positions={groups.mis} interactive={false}
          pathOptions={{ color: OVERLAY.misreported, weight: 7, opacity: 0.55, dashArray: "2 6" }} />
      )}

      {p.baseline && p.baseline.length > 1 && (
        <Polyline positions={p.baseline} interactive={false}
          pathOptions={{ color: OVERLAY.baseline, weight: 3, opacity: 0.9, dashArray: "8 6" }} />
      )}
      {p.initialPlan && p.initialPlan.length > 1 && (
        <Polyline positions={p.initialPlan} interactive={false}
          pathOptions={{ color: OVERLAY.initial, weight: 2, opacity: 0.8, dashArray: "1 5" }} />
      )}
      {(p.alternatives ?? []).map((a, i) => (
        <Polyline key={`alt${i}`} positions={a} interactive={false}
          pathOptions={{ color: OVERLAY.alternative, weight: 3, opacity: 0.75, dashArray: "6 6" }} />
      ))}
      {p.plan && p.plan.length > 1 && (
        <>
          <Polyline positions={p.plan} interactive={false} pathOptions={{ color: "#0b111b", weight: 8, opacity: 0.8 }} />
          <Polyline positions={p.plan} interactive={false} pathOptions={{ color: OVERLAY.selected, weight: 5, opacity: 1 }} />
        </>
      )}
      {(p.driven ?? []).map((d, i) => (
        <Polyline key={`drv${i}`} positions={d} interactive={false}
          pathOptions={{ color: OVERLAY.driven, weight: 5, opacity: 0.95 }} />
      ))}
      {(p.disrupted ?? []).map((d, i) => (
        <Polyline key={`dis${i}`} positions={d.coords}
          pathOptions={{ color: d.misleading ? OVERLAY.misreported : OVERLAY.disrupted, weight: 9, opacity: 0.85 }}>
          <Tooltip sticky>{d.label}{d.misleading ? " (misleading report)" : ""}</Tooltip>
        </Polyline>
      ))}
      {selected && (
        <Polyline positions={selected.coords} interactive={false} pathOptions={{ color: "#ffffff", weight: 10, opacity: 0.5 }} />
      )}

      {p.source && (
        <CircleMarker center={p.source} radius={8} pathOptions={{ color: "#0b111b", weight: 2, fillColor: "#22c55e", fillOpacity: 1 }}>
          <Tooltip direction="top">Source (fixed)</Tooltip>
        </CircleMarker>
      )}
      {p.target && (
        <CircleMarker center={p.target} radius={8} pathOptions={{ color: "#0b111b", weight: 2, fillColor: "#ef4444", fillOpacity: 1 }}>
          <Tooltip direction="top">Destination (fixed)</Tooltip>
        </CircleMarker>
      )}
      {p.vehicle && (
        <CircleMarker center={p.vehicle} radius={7} pathOptions={{ color: "#ffffff", weight: 3, fillColor: "#2563eb", fillOpacity: 1 }}>
          <Tooltip direction="top" permanent>Vehicle</Tooltip>
        </CircleMarker>
      )}
      {p.children}
    </MapContainer>
  );
}

export function MapLegend() {
  const items: [string, string, string?][] = [
    ...ROAD_CATEGORIES.map((c) => [ROAD_STYLE[c].color, `${ROAD_STYLE[c].label} (${ROAD_STYLE[c].rule})`, c === "blocked" ? "4 4" : undefined] as [string, string, string?]),
    [OVERLAY.selected, "Selected (planned) route"],
    [OVERLAY.alternative, "Alternative routes", "6 6"],
    [OVERLAY.driven, "Driven so far"],
    [OVERLAY.baseline, "No-disruption baseline route", "8 6"],
    [OVERLAY.disrupted, "Physically disrupted segment"],
    [OVERLAY.misreported, "Misreported segment (reported ≠ actual)", "2 6"],
  ];
  return (
    <ul className="grid grid-cols-1 gap-x-4 gap-y-1 text-[11px] text-ink-300 sm:grid-cols-2">
      {items.map(([color, label, dash]) => (
        <li key={label} className="flex items-center gap-2">
          <svg width="26" height="8" aria-hidden><line x1="1" y1="4" x2="25" y2="4" stroke={color} strokeWidth="4" strokeDasharray={dash} /></svg>
          {label}
        </li>
      ))}
      <li className="flex items-center gap-2"><span className="h-3 w-3 rounded-full bg-[#22c55e] ring-2 ring-ink-950" /> Source · <span className="h-3 w-3 rounded-full bg-[#ef4444] ring-2 ring-ink-950" /> Destination · <span className="h-3 w-3 rounded-full bg-[#2563eb] ring-2 ring-white" /> Vehicle</li>
    </ul>
  );
}
