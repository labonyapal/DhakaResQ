import type { ButtonHTMLAttributes, ReactNode, SelectHTMLAttributes, InputHTMLAttributes } from "react";
import type { IncidentStatus, Priority, RType, ResourceState } from "../types/api";
import { PRIORITY_COLOR, PRIORITY_LABEL, RTYPE_COLOR, RTYPE_LABEL, STATE_LABEL, STATUS_LABEL } from "../types/labels";

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

export function Card({ title, actions, children, className, bodyClass }: {
  title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; bodyClass?: string;
}) {
  return (
    <section className={cx("rounded-xl border border-ink-700 bg-ink-900/80 shadow-sm", className)}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-3 border-b border-ink-700/70 px-4 py-2.5">
          <h2 className="text-[13px] font-semibold uppercase tracking-wide text-ink-300">{title}</h2>
          <div className="flex items-center gap-2">{actions}</div>
        </header>
      )}
      <div className={cx("p-4", bodyClass)}>{children}</div>
    </section>
  );
}

type BtnVariant = "primary" | "secondary" | "ghost" | "danger";
export function Button({ variant = "secondary", busy, className, children, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: BtnVariant; busy?: boolean }) {
  const styles: Record<BtnVariant, string> = {
    primary: "bg-accent text-ink-950 hover:bg-sky-300 font-semibold",
    secondary: "bg-ink-800 text-ink-100 border border-ink-600 hover:bg-ink-700",
    ghost: "text-ink-300 hover:bg-ink-800 hover:text-ink-100",
    danger: "bg-rose-500/15 text-rose-300 border border-rose-500/40 hover:bg-rose-500/25",
  };
  return (
    <button
      {...rest}
      disabled={rest.disabled || busy}
      className={cx("inline-flex items-center justify-center gap-2 rounded-lg px-3 py-1.5 text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50", styles[variant], className)}
    >
      {busy && <Spinner small />}
      {children}
    </button>
  );
}

export function Spinner({ small }: { small?: boolean }) {
  return (
    <span
      role="status"
      aria-label="Loading"
      className={cx("inline-block animate-spin rounded-full border-2 border-ink-500 border-t-accent", small ? "h-3.5 w-3.5" : "h-5 w-5")}
    />
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="flex flex-col gap-1 text-xs text-ink-300">
      <span className="font-medium">{label}</span>
      {children}
      {hint && <span className="text-[11px] text-ink-500">{hint}</span>}
    </label>
  );
}

const inputCls = "rounded-lg border border-ink-600 bg-ink-850 px-2.5 py-1.5 text-sm text-ink-100 placeholder:text-ink-500 focus:border-accent focus:outline-none";
export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={cx(inputCls, props.className)} />;
}
export function Select(props: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={cx(inputCls, "pr-7", props.className)} />;
}

export function Pill({ color, children, className, title }: { color: string; children: ReactNode; className?: string; title?: string }) {
  return (
    <span
      title={title}
      className={cx("inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium", className)}
      style={{ color, backgroundColor: `${color}1f`, boxShadow: `inset 0 0 0 1px ${color}55` }}
    >
      {children}
    </span>
  );
}

export function PriorityBadge({ p }: { p: Priority }) {
  return (
    <Pill color={PRIORITY_COLOR[p]}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: PRIORITY_COLOR[p] }} />
      {PRIORITY_LABEL[p]}
    </Pill>
  );
}

const STATUS_COLOR: Record<IncidentStatus, string> = {
  open: "#9fb0c8", allocated: "#22c55e", partial: "#eab308", unallocated: "#ef4444", closed: "#64748b",
};
export function StatusBadge({ s }: { s: IncidentStatus }) {
  return <Pill color={STATUS_COLOR[s]}>{STATUS_LABEL[s]}</Pill>;
}

const STATE_COLOR: Record<ResourceState, string> = {
  available: "#22c55e", assigned: "#60a5fa", en_route: "#38bdf8", on_scene: "#f59e0b",
  returning: "#a78bfa", unavailable: "#64748b",
};
export function StateBadge({ s }: { s: ResourceState }) {
  return <Pill color={STATE_COLOR[s] ?? "#9fb0c8"}>{STATE_LABEL[s] ?? s}</Pill>;
}

export function TypeBadge({ t }: { t: RType }) {
  return <Pill color={RTYPE_COLOR[t]}>{RTYPE_LABEL[t]}</Pill>;
}

export function Stat({ label, value, sub, accent }: { label: string; value: ReactNode; sub?: ReactNode; accent?: string }) {
  return (
    <div className="rounded-xl border border-ink-700 bg-ink-900/80 px-4 py-3">
      <div className="text-[11px] font-medium uppercase tracking-wide text-ink-400">{label}</div>
      <div className="tabular mt-1 text-2xl font-semibold" style={accent ? { color: accent } : undefined}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-ink-400">{sub}</div>}
    </div>
  );
}

export function ErrorBanner({ error }: { error: string | null | undefined }) {
  if (!error) return null;
  return (
    <div role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
      {error}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-ink-700 px-6 py-10 text-center">
      <div className="text-sm font-medium text-ink-200">{title}</div>
      {children && <div className="max-w-md text-xs text-ink-400">{children}</div>}
    </div>
  );
}

export function SimBadge() {
  return (
    <span className="rounded-md border border-amber-400/50 bg-amber-400/10 px-1.5 py-0.5 text-[10px] font-bold tracking-widest text-amber-300">
      SIMULATED
    </span>
  );
}

export function Bar({ value, max, color }: { value: number; max: number; color: string }) {
  const pct = max > 0 ? Math.min(100, (100 * value) / max) : 0;
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-ink-700">
      <div className="h-full rounded-full" style={{ width: `${pct}%`, background: color }} />
    </div>
  );
}

export const th = "px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-ink-400";
export const td = "px-3 py-2 align-top";
