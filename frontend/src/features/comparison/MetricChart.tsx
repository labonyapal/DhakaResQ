import { Bar, BarChart, CartesianGrid, Cell, ErrorBar, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Algorithm, AggStat } from "../../types/api";
import { ALGO_COLOR, ALGO_LABEL, ALGO_SHORT, fmt } from "../../types/labels";

export interface MetricDatum {
  alg: Algorithm;
  mean: number;
  std: number;
  n: number;
}

/** One metric, one axis: bars = mean across runs, whiskers = ±1 standard deviation.
 *  Algorithm identity is carried by the x-axis label as well as the fixed categorical colour. */
export default function MetricChart({ title, unit, data, digits = 1 }: {
  title: string; unit?: string; data: MetricDatum[]; digits?: number;
}) {
  return (
    <figure className="rounded-xl border border-ink-700 bg-ink-900/80 p-3">
      <figcaption className="mb-1 flex items-baseline justify-between gap-2">
        <span className="text-xs font-semibold text-ink-200">{title}</span>
        <span className="text-[10px] text-ink-400">mean ± sd{unit ? ` · ${unit}` : ""}</span>
      </figcaption>
      <div className="h-44">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 16, right: 8, bottom: 0, left: 0 }} barCategoryGap="28%">
            <CartesianGrid vertical={false} stroke="#1f2d42" />
            <XAxis dataKey="alg" tickFormatter={(a: Algorithm) => ALGO_SHORT[a]} tick={{ fill: "#9fb0c8", fontSize: 11 }}
              axisLine={{ stroke: "#2c3d56" }} tickLine={false} />
            <YAxis tick={{ fill: "#7186a3", fontSize: 10 }} axisLine={false} tickLine={false} width={48}
              tickFormatter={(v: number) => fmt.n(v, v < 10 && v !== 0 ? 1 : 0)} />
            <Tooltip
              cursor={{ fill: "#ffffff0d" }}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const d = payload[0].payload as MetricDatum;
                return (
                  <div className="rounded-lg border border-ink-600 bg-ink-850 px-3 py-2 text-xs shadow-lg">
                    <div className="mb-0.5 flex items-center gap-1.5 font-semibold text-ink-100">
                      <span className="h-2 w-2 rounded-sm" style={{ background: ALGO_COLOR[d.alg] }} />{ALGO_LABEL[d.alg]}
                    </div>
                    <div className="tabular text-ink-200">{fmt.n(d.mean, digits)}{unit ? ` ${unit}` : ""} ± {fmt.n(d.std, digits)}</div>
                    <div className="text-ink-400">{d.n} run{d.n === 1 ? "" : "s"}</div>
                  </div>
                );
              }}
            />
            <Bar dataKey="mean" radius={[4, 4, 0, 0]} isAnimationActive={false} maxBarSize={44}
              label={{ position: "top", fill: "#c9d4e3", fontSize: 10, formatter: (v: unknown) => fmt.n(Number(v), digits) }}>
              {data.map((d) => <Cell key={d.alg} fill={ALGO_COLOR[d.alg]} />)}
              <ErrorBar dataKey="std" width={6} stroke="#c9d4e3" strokeWidth={1.2} direction="y" />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

export function toData(agg: Record<string, Record<string, AggStat | number>>, key: string, algs: Algorithm[]): MetricDatum[] {
  return algs.filter((a) => agg[a]).map((a) => {
    const s = agg[a][key] as AggStat | undefined;
    return { alg: a, mean: s?.mean ?? 0, std: s?.std ?? 0, n: Number(agg[a].runs ?? 0) };
  });
}
