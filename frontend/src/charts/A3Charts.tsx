import {
  Bar, BarChart, CartesianGrid, ErrorBar, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

export interface Series {
  key: string;
  label: string;
  color: string;
  dash?: string;
}

const axisTick = { fill: "#7186a3", fontSize: 10 };
const fmtNum = (v: number) => {
  const a = Math.abs(v);
  if (a >= 10000) return `${(v / 1000).toFixed(0)}k`;
  if (a >= 1000) return `${(v / 1000).toFixed(1)}k`;
  if (a >= 100 || Number.isInteger(v)) return v.toFixed(0);
  return a >= 10 ? v.toFixed(1) : v.toFixed(2);
};

function TipBox({ title, rows }: { title: string; rows: { color: string; label: string; value: string }[] }) {
  return (
    <div className="rounded-lg border border-ink-600 bg-ink-850 px-3 py-2 text-xs shadow-lg">
      <div className="mb-1 font-semibold text-ink-100">{title}</div>
      {rows.map((r) => (
        <div key={r.label} className="flex items-center gap-2 text-ink-200">
          <span className="h-2 w-2 rounded-sm" style={{ background: r.color }} />{r.label}: <span className="tabular">{r.value}</span>
        </div>
      ))}
    </div>
  );
}

/** Multi-series line chart on ONE y-axis (optionally log scales), whiskers = ±1 SD when given. */
export function A3LineChart({ title, subtitle, data, x, xLabel, series, logX, logY, yLabel, reference, height = 220, digits = 2, yDomain }: {
  title: string; subtitle?: string; data: Record<string, number | string | null>[]; x: string; xLabel: string;
  series: Series[]; logX?: boolean; logY?: boolean; yLabel?: string; reference?: { y: number; label: string };
  height?: number; digits?: number; yDomain?: [number, number];
}) {
  return (
    <figure className="rounded-xl border border-ink-700 bg-ink-900/80 p-3">
      <figcaption className="mb-1 flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-xs font-semibold text-ink-200">{title}</span>
        {subtitle && <span className="text-[10px] text-ink-400">{subtitle}</span>}
      </figcaption>
      <div style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 10, right: 12, bottom: 14, left: 4 }}>
            <CartesianGrid stroke="#1f2d42" />
            <XAxis dataKey={x} type="number" scale={logX ? "log" : "linear"} domain={["dataMin", "dataMax"]} allowDataOverflow
              ticks={data.map((d) => Number(d[x]))} tickFormatter={(v: number) => fmtNum(v)} tick={axisTick} padding={{ left: 18, right: 18 }}
              axisLine={{ stroke: "#2c3d56" }} tickLine={false}
              label={{ value: xLabel, position: "insideBottom", offset: -8, fill: "#7186a3", fontSize: 10 }} />
            <YAxis scale={logY ? "log" : "linear"} domain={yDomain ?? ["auto", "auto"]} allowDataOverflow={false}
              tick={axisTick} axisLine={false} tickLine={false} width={52} tickFormatter={(v: number) => fmtNum(v)}
              label={yLabel ? { value: yLabel, angle: -90, position: "insideLeft", fill: "#7186a3", fontSize: 10, dy: 40 } : undefined} />
            <Tooltip content={({ active, payload, label }) => {
              if (!active || !payload?.length) return null;
              return <TipBox title={`${xLabel}: ${Number(label).toLocaleString()}`} rows={series.filter((s) => payload.some((p) => p.dataKey === s.key)).map((s) => {
                const row = payload[0].payload as Record<string, number | null>;
                const v = row[s.key], sd = row[`${s.key}_sd`];
                return { color: s.color, label: s.label, value: v === null || v === undefined ? "—" : `${Number(v).toFixed(digits)}${sd ? ` ± ${Number(sd).toFixed(digits)}` : ""}` };
              })} />;
            }} />
            {series.length > 1 && <Legend verticalAlign="top" height={22} iconType="plainline" itemSorter={null} wrapperStyle={{ fontSize: 11, color: "#c9d4e3" }} />}
            {reference && <ReferenceLine y={reference.y} stroke="#9fb0c8" strokeDasharray="4 4" label={{ value: reference.label, fill: "#9fb0c8", fontSize: 10, position: "insideTopRight" }} />}
            {series.map((s) => (
              <Line key={s.key} dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={2} strokeDasharray={s.dash}
                dot={{ r: 4, fill: s.color, stroke: "#0b111b", strokeWidth: 2 }} isAnimationActive={false} connectNulls>
                {data.some((d) => d[`${s.key}_sd`] !== undefined) && <ErrorBar dataKey={`${s.key}_sd`} width={5} stroke={s.color} direction="y" />}
              </Line>
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

/** Grouped bars: categories on x, one bar per series (identity also in the legend + tooltip). */
export function A3BarChart({ title, subtitle, data, x, series, height = 200, digits = 0, unit }: {
  title: string; subtitle?: string; data: Record<string, number | string | null>[]; x: string; series: Series[];
  height?: number; digits?: number; unit?: string;
}) {
  return (
    <figure className="rounded-xl border border-ink-700 bg-ink-900/80 p-3">
      <figcaption className="mb-1 flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-xs font-semibold text-ink-200">{title}</span>
        {subtitle && <span className="text-[10px] text-ink-400">{subtitle}</span>}
      </figcaption>
      <div style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 16, right: 8, bottom: 0, left: 0 }} barCategoryGap="24%" barGap={2}>
            <CartesianGrid vertical={false} stroke="#1f2d42" />
            <XAxis dataKey={x} tick={{ fill: "#9fb0c8", fontSize: 11 }} axisLine={{ stroke: "#2c3d56" }} tickLine={false} />
            <YAxis tick={axisTick} axisLine={false} tickLine={false} width={48} tickFormatter={(v: number) => fmtNum(v)} />
            <Tooltip cursor={{ fill: "#ffffff0d" }} content={({ active, payload, label }) => {
              if (!active || !payload?.length) return null;
              return <TipBox title={String(label)} rows={payload.map((p) => {
                const s = series.find((q) => q.key === p.dataKey)!;
                return { color: s.color, label: s.label, value: p.value === null || p.value === undefined ? "—" : `${Number(p.value).toFixed(digits)}${unit ? ` ${unit}` : ""}` };
              })} />;
            }} />
            {series.length > 1 && <Legend verticalAlign="top" height={22} iconType="square" itemSorter={null} wrapperStyle={{ fontSize: 11, color: "#c9d4e3" }} />}
            {series.map((s) => (
              <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} radius={[4, 4, 0, 0]} maxBarSize={36} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
