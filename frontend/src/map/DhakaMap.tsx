import L from "leaflet";
import { useEffect, useMemo, useState } from "react";
import {
  Circle, CircleMarker, GeoJSON, LayerGroup, LayersControl, MapContainer, Marker, Polyline, Popup,
  TileLayer, Tooltip, useMap, useMapEvents,
} from "react-leaflet";
import { api } from "../services/api";
import type { Base, ConditionsLayer, GeoJSONFC, Incident } from "../types/api";
import { CATEGORY_LABEL, PRIORITY_COLOR, PRIORITY_LABEL, STATUS_LABEL, fmt } from "../types/labels";

export const DHAKA_CENTER: [number, number] = [23.785, 90.405];

export interface MapRoute {
  coords: [number, number][];
  color: string;
  dashed?: boolean;
  weight?: number;
  label?: string;
}
export interface DispatchLink {
  from: [number, number];
  to: [number, number];
  color: string;
  label: string;
}

let roadsPromise: Promise<GeoJSONFC> | null = null;
function loadRoads() {
  roadsPromise ??= api.roads("major").catch((e) => { roadsPromise = null; throw e; });
  return roadsPromise;
}

const BASE_STYLE: Record<Base["kind"], { letter: string; color: string; label: string }> = {
  hospital: { letter: "H", color: "#2dd4bf", label: "Hospital (ambulances)" },
  fire_station: { letter: "F", color: "#fb7185", label: "Fire station" },
  rescue_base: { letter: "R", color: "#a78bfa", label: "Rescue base" },
};
const iconCache = new Map<string, L.DivIcon>();
function baseIcon(kind: Base["kind"]) {
  if (!iconCache.has(kind)) {
    const s = BASE_STYLE[kind];
    iconCache.set(kind, L.divIcon({
      className: "",
      html: `<div class="base-icon" style="background:${s.color}">${s.letter}</div>`,
      iconSize: [22, 22],
      iconAnchor: [11, 11],
    }));
  }
  return iconCache.get(kind)!;
}

function ClickCapture({ onClick }: { onClick?: (lat: number, lon: number) => void }) {
  useMapEvents({ click: (e) => onClick?.(e.latlng.lat, e.latlng.lng) });
  return null;
}

function FitTo({ bounds }: { bounds: [number, number][] | undefined }) {
  const map = useMap();
  const key = bounds ? JSON.stringify([bounds[0], bounds[bounds.length - 1], bounds.length]) : "";
  useEffect(() => {
    if (bounds && bounds.length > 1) map.fitBounds(L.latLngBounds(bounds), { padding: [40, 40], maxZoom: 15 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return null;
}

export default function DhakaMap(props: {
  incidents?: Incident[];
  bases?: Base[];
  baseUnits?: Record<string, number>;
  conditions?: ConditionsLayer | null;
  routes?: MapRoute[];
  links?: DispatchLink[];
  selectedIncident?: string | null;
  onIncidentClick?: (inc: Incident) => void;
  onMapClick?: (lat: number, lon: number) => void;
  pickedPoint?: [number, number] | null;
  fitBounds?: [number, number][];
  className?: string;
  showRoadsDefault?: boolean;
}) {
  const [roads, setRoads] = useState<GeoJSONFC | null>(null);
  useEffect(() => { loadRoads().then(setRoads).catch(() => setRoads(null)); }, []);

  const incidents = useMemo(
    () => [...(props.incidents ?? [])].sort((a, b) => (a.priority < b.priority ? 1 : -1)),
    [props.incidents],
  );

  return (
    <MapContainer center={DHAKA_CENTER} zoom={12} minZoom={11} maxZoom={18} className={props.className ?? "h-full w-full"} preferCanvas>
      <TileLayer
        className="tiles-dim"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · routing graph: OSM Overpass extract'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={19}
      />
      <ClickCapture onClick={props.onMapClick} />
      <FitTo bounds={props.fitBounds} />
      <LayersControl position="topright">
        <LayersControl.Overlay checked={props.showRoadsDefault ?? true} name="Routing graph (major OSM roads)">
          <LayerGroup>
            {roads && (
              <GeoJSON
                key="roads"
                data={roads as unknown as GeoJSON.FeatureCollection}
                style={() => ({ color: "#60a5fa", weight: 1.2, opacity: 0.45 })}
                interactive={false}
              />
            )}
          </LayerGroup>
        </LayersControl.Overlay>
        <LayersControl.Overlay checked name="Road conditions (simulated)">
          <LayerGroup>
            {props.conditions && (
              <GeoJSON
                key={`cond-${props.conditions.edges.features.length}-${props.conditions.zones.map((z) => z.active).join("")}`}
                data={props.conditions.edges as unknown as GeoJSON.FeatureCollection}
                style={(f) => {
                  const kind = f?.properties?.kind;
                  const active = f?.properties?.active !== false;
                  return kind === "closure"
                    ? { color: "#ef4444", weight: 5, opacity: active ? 0.95 : 0.25, dashArray: "4 4" }
                    : { color: "#0ea5e9", weight: 3, opacity: active ? 0.75 : 0.2 };
                }}
                onEachFeature={(f, layer) => layer.bindTooltip(String(f.properties?.label ?? ""), { sticky: true })}
              />
            )}
            {props.conditions?.zones.map((z) => (
              <Circle key={z.id} center={[z.lat, z.lon]} radius={z.radius_m}
                pathOptions={{ color: "#0ea5e9", weight: 1, fillOpacity: z.active ? 0.12 : 0.03, dashArray: "3 5" }}>
                <Tooltip>{z.label} · ×{z.factor} travel time{z.active ? "" : " (cleared)"}</Tooltip>
              </Circle>
            ))}
          </LayerGroup>
        </LayersControl.Overlay>
        <LayersControl.Overlay checked name="Resource bases">
          <LayerGroup>
            {props.bases?.map((b) => (
              <Marker key={b.id} position={[b.lat, b.lon]} icon={baseIcon(b.kind)}>
                <Popup>
                  <div className="text-xs">
                    <div className="font-semibold">{b.name}</div>
                    <div>{BASE_STYLE[b.kind].label} · {b.id}</div>
                    <div>Units in scenario: {props.baseUnits?.[b.id] ?? 0} (simulated)</div>
                    <div className="opacity-70">Location source: {b.source}</div>
                  </div>
                </Popup>
              </Marker>
            ))}
          </LayerGroup>
        </LayersControl.Overlay>
        <LayersControl.Overlay checked name="Dispatch links">
          <LayerGroup>
            {props.links?.map((l, i) => (
              <Polyline key={i} positions={[l.from, l.to]} pathOptions={{ color: l.color, weight: 1.2, opacity: 0.55, dashArray: "2 6" }}>
                <Tooltip sticky>{l.label}</Tooltip>
              </Polyline>
            ))}
          </LayerGroup>
        </LayersControl.Overlay>
        <LayersControl.Overlay checked name="Incidents">
          <LayerGroup>
            {incidents.map((inc) => {
              const sel = inc.code === props.selectedIncident;
              const ring = inc.status === "allocated" ? "#22c55e" : inc.status === "partial" ? "#eab308"
                : inc.status === "unallocated" ? "#ef4444" : "#0b111b";
              return (
                <CircleMarker
                  key={inc.id}
                  center={[inc.lat, inc.lon]}
                  radius={sel ? 10 : inc.priority === "super_emergency" ? 7 : 6}
                  pathOptions={{ color: sel ? "#ffffff" : ring, weight: sel ? 3 : 2, fillColor: PRIORITY_COLOR[inc.priority], fillOpacity: inc.status === "closed" ? 0.3 : 0.9 }}
                  eventHandlers={{ click: () => props.onIncidentClick?.(inc) }}
                >
                  <Tooltip direction="top" offset={[0, -6]}>
                    <div className="text-xs">
                      <b>{inc.code}</b> · {CATEGORY_LABEL[inc.category]} · {PRIORITY_LABEL[inc.priority]}<br />
                      {STATUS_LABEL[inc.status]} · reported {fmt.simTime(inc.reported_minute)} · {inc.location_label}
                    </div>
                  </Tooltip>
                </CircleMarker>
              );
            })}
          </LayerGroup>
        </LayersControl.Overlay>
      </LayersControl>
      {props.routes?.map((r, i) => (
        <Polyline key={`r${i}`} positions={r.coords}
          pathOptions={{ color: r.color, weight: r.weight ?? 5, opacity: 0.95, dashArray: r.dashed ? "8 8" : undefined }}>
          {r.label && <Tooltip sticky>{r.label}</Tooltip>}
        </Polyline>
      ))}
      {props.pickedPoint && (
        <CircleMarker center={props.pickedPoint} radius={9} pathOptions={{ color: "#fff", weight: 2, fillColor: "#60a5fa", fillOpacity: 0.8 }} />
      )}
    </MapContainer>
  );
}

export function MapLegend() {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px] text-ink-300">
      {(Object.keys(PRIORITY_COLOR) as (keyof typeof PRIORITY_COLOR)[]).map((p) => (
        <span key={p} className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full" style={{ background: PRIORITY_COLOR[p] }} />{PRIORITY_LABEL[p]}
        </span>
      ))}
      <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full border-2 border-emerald-500" />allocated</span>
      <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full border-2 border-yellow-500" />partial</span>
      <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full border-2 border-red-500" />unallocated</span>
      {Object.values(BASE_STYLE).map((b) => (
        <span key={b.letter} className="flex items-center gap-1.5">
          <span className="grid h-3.5 w-3.5 place-items-center rounded text-[8px] font-bold text-ink-950" style={{ background: b.color }}>{b.letter}</span>{b.label}
        </span>
      ))}
      <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 border-t-2 border-dashed border-red-500" />closure</span>
      <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 bg-sky-500" />waterlogged</span>
    </div>
  );
}
