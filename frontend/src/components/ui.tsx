// Shared building blocks for every page: cards, stats, tags, tables, tabs and formatting.

import { useState, type ReactNode } from "react";

import { bankInfo } from "../lib/banks";
import { AlertIcon } from "./icons";

// ---------- formatting ----------

export function taka(amount: number | null | undefined): string {
  return amount === null || amount === undefined ? "–" : `${amount.toLocaleString("en-IN")} Tk`;
}

export function clock(iso: string | null | undefined): string {
  if (!iso) return "–";
  const date = new Date(iso);
  return date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Dhaka" });
}

export function usd(amount: number | null | undefined, digits = 4): string {
  return `$${(amount ?? 0).toFixed(digits)}`;
}

export function humanize(value: string | null | undefined): string {
  if (!value) return "–";
  const text = value.replaceAll("_", " ").toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

// ---------- layout ----------

export function PageHeader({
  title,
  subtitle,
  actions,
  eyebrow,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  eyebrow?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <div className="mb-1 text-xs font-medium text-slate-500">{eyebrow}</div>}
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Card({
  title,
  subtitle,
  children,
  right,
  className = "",
  padded = true,
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  children: ReactNode;
  right?: ReactNode;
  className?: string;
  padded?: boolean;
}) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white shadow-sm ${className}`}>
      {(title || right) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3.5">
          <div>
            {title && <h2 className="text-sm font-semibold text-slate-800">{title}</h2>}
            {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
          </div>
          {right}
        </div>
      )}
      <div className={padded ? "p-5" : ""}>{children}</div>
    </section>
  );
}

const STAT_TONE = {
  slate: "bg-slate-100 text-slate-600",
  red: "bg-red-50 text-red-600",
  amber: "bg-amber-50 text-amber-600",
  emerald: "bg-emerald-50 text-emerald-600",
  sky: "bg-sky-50 text-sky-600",
  violet: "bg-violet-50 text-violet-600",
};

export function Stat({
  label,
  value,
  hint,
  icon,
  tone = "slate",
  valueClass = "",
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: ReactNode;
  tone?: keyof typeof STAT_TONE;
  valueClass?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-xs font-medium text-slate-500">{label}</div>
          <div className={`mt-1.5 truncate text-2xl font-semibold tracking-tight ${valueClass}`}>{value}</div>
        </div>
        {icon && <div className={`rounded-lg p-2 ${STAT_TONE[tone]}`}>{icon}</div>}
      </div>
      {hint && <div className="mt-2 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

export function EmptyState({ title, hint, icon }: { title: string; hint?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-10 text-center">
      {icon && <div className="mb-3 rounded-full bg-slate-100 p-3 text-slate-400">{icon}</div>}
      <p className="text-sm font-medium text-slate-600">{title}</p>
      {hint && <p className="mt-1 max-w-sm text-xs text-slate-400">{hint}</p>}
    </div>
  );
}

export function Skeleton({ className = "h-4 w-full" }: { className?: string }) {
  return <div className={`animate-pulse rounded bg-slate-200/70 ${className}`} />;
}

export function LoadingRows({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-3 p-5">
      {Array.from({ length: rows }).map((_, index) => (
        <Skeleton key={index} className="h-5 w-full" />
      ))}
    </div>
  );
}

// ---------- tags and states ----------

export function BankTag({ bank, full = false }: { bank: string | null | undefined; full?: boolean }) {
  if (!bank) return null;
  const info = bankInfo(bank);
  return (
    <span
      title={info.name}
      className={`inline-flex items-center gap-1.5 rounded-md px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset ${info.tag}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${info.dot}`} />
      {full ? info.name : info.id}
    </span>
  );
}

const URGENCY_STYLE: Record<string, string> = {
  HIGH: "bg-red-50 text-red-700 ring-red-200",
  MEDIUM: "bg-amber-50 text-amber-800 ring-amber-200",
  LOW: "bg-slate-50 text-slate-600 ring-slate-200",
};
const URGENCY_DOT: Record<string, string> = { HIGH: "bg-red-500", MEDIUM: "bg-amber-500", LOW: "bg-slate-400" };

export function urgencyLabel(level: string): string {
  return level === "HIGH" ? "Urgent" : level === "MEDIUM" ? "Unsure" : "Normal";
}

export function UrgencyBadge({ level, why, compact = false }: { level: string; why?: string; compact?: boolean }) {
  return (
    <span
      title={why}
      className={`inline-flex max-w-full items-center gap-1.5 rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${URGENCY_STYLE[level] ?? URGENCY_STYLE.LOW}`}
    >
      <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${URGENCY_DOT[level] ?? URGENCY_DOT.LOW}`} />
      <span className="shrink-0">{urgencyLabel(level)}</span>
      {why && !compact ? <span className="truncate font-normal opacity-80">· {why}</span> : null}
    </span>
  );
}

const STATE_STYLE: Record<string, string> = {
  OPEN: "bg-sky-50 text-sky-700 ring-sky-200",
  REVIEW: "bg-violet-50 text-violet-700 ring-violet-200",
  CLOSED: "bg-slate-100 text-slate-600 ring-slate-200",
  RECOVERED: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  PARTIAL: "bg-lime-50 text-lime-800 ring-lime-200",
  LOST: "bg-rose-50 text-rose-700 ring-rose-200",
  REJECTED: "bg-slate-100 text-slate-700 ring-slate-200",
  RELEASED: "bg-sky-50 text-sky-700 ring-sky-200",
  RELEASE_REFUSED: "bg-slate-100 text-slate-700 ring-slate-200",
  DUPLICATE: "bg-slate-100 text-slate-600 ring-slate-200",
  ACTIVE_PERM: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  ACTIVE_TEMP: "bg-amber-50 text-amber-800 ring-amber-200",
  CONFIRMING: "bg-amber-50 text-amber-800 ring-amber-200",
  REQUESTED: "bg-sky-50 text-sky-700 ring-sky-200",
  LAPSED: "bg-rose-50 text-rose-700 ring-rose-200",
  FAILED: "bg-red-50 text-red-700 ring-red-200",
  UNCERTAIN: "bg-amber-50 text-amber-800 ring-amber-200",
  RETRY_WAIT: "bg-amber-50 text-amber-800 ring-amber-200",
  REJECTED_FREEZE: "bg-rose-50 text-rose-700 ring-rose-200",
  APPROVED: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  PENDING: "bg-amber-50 text-amber-800 ring-amber-200",
  SUSPENDED: "bg-red-50 text-red-700 ring-red-200",
  IN_FORCE: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  REPLACED: "bg-slate-100 text-slate-600 ring-slate-200",
  ENDED: "bg-slate-100 text-slate-600 ring-slate-200",
  OK: "bg-emerald-50 text-emerald-700 ring-emerald-200",
};

const STATE_LABEL: Record<string, string> = {
  ACTIVE_PERM: "Frozen",
  ACTIVE_TEMP: "Temporary hold",
  OPEN: "Open",
  REVIEW: "In review",
};

export function Pill({ value, label }: { value: string | null | undefined; label?: string }) {
  if (!value) return null;
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${STATE_STYLE[value] ?? "bg-slate-50 text-slate-700 ring-slate-200"}`}
    >
      {label ?? STATE_LABEL[value] ?? humanize(value)}
    </span>
  );
}

export function Mono({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <span className={`font-mono text-[12px] text-slate-700 ${className}`}>{children}</span>;
}

// ---------- feedback ----------

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
      <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
      <span>{String((error as Error).message ?? error)}</span>
    </div>
  );
}

export function Callout({
  tone = "info",
  title,
  children,
  icon,
}: {
  tone?: "info" | "warn" | "danger" | "ok";
  title?: ReactNode;
  children?: ReactNode;
  icon?: ReactNode;
}) {
  const tones = {
    info: "border-sky-200 bg-sky-50 text-sky-900",
    warn: "border-amber-200 bg-amber-50 text-amber-900",
    danger: "border-red-200 bg-red-50 text-red-900",
    ok: "border-emerald-200 bg-emerald-50 text-emerald-900",
  };
  return (
    <div className={`flex gap-3 rounded-xl border px-4 py-3 text-sm ${tones[tone]}`}>
      {icon && <div className="mt-0.5 shrink-0">{icon}</div>}
      <div className="min-w-0">
        {title && <div className="font-semibold">{title}</div>}
        {children && <div className={title ? "mt-0.5 opacity-90" : ""}>{children}</div>}
      </div>
    </div>
  );
}

// ---------- controls ----------

export function Button(
  props: React.ButtonHTMLAttributes<HTMLButtonElement> & {
    tone?: "primary" | "danger" | "plain" | "ghost" | "success";
    size?: "sm" | "md";
  },
) {
  const { tone = "primary", size = "md", className = "", ...rest } = props;
  const tones = {
    primary: "bg-slate-900 text-white shadow-sm hover:bg-slate-800",
    danger: "bg-red-600 text-white shadow-sm hover:bg-red-500",
    success: "bg-emerald-600 text-white shadow-sm hover:bg-emerald-500",
    plain: "border border-slate-300 bg-white text-slate-700 shadow-sm hover:bg-slate-50",
    ghost: "text-slate-600 hover:bg-slate-100",
  };
  const sizes = { sm: "px-2.5 py-1 text-xs", md: "px-3.5 py-2 text-sm" };
  return (
    <button
      {...rest}
      className={`inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-400 disabled:cursor-not-allowed disabled:opacity-50 ${sizes[size]} ${tones[tone]} ${className}`}
    />
  );
}

/** A button that asks "Are you sure?" inline before it acts. */
export function ConfirmButton({
  children,
  confirmLabel = "Confirm",
  onConfirm,
  tone = "danger",
  size = "sm",
  disabled,
}: {
  children: ReactNode;
  confirmLabel?: string;
  onConfirm: () => void;
  tone?: "danger" | "primary" | "plain";
  size?: "sm" | "md";
  disabled?: boolean;
}) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <Button tone={tone === "danger" ? "plain" : tone} size={size} disabled={disabled} onClick={() => setAsking(true)}>
        {children}
      </Button>
    );
  }
  return (
    <span className="inline-flex items-center gap-1">
      <Button
        tone={tone}
        size={size}
        onClick={() => {
          setAsking(false);
          onConfirm();
        }}
      >
        {confirmLabel}
      </Button>
      <Button tone="ghost" size={size} onClick={() => setAsking(false)}>
        Cancel
      </Button>
    </span>
  );
}

export const inputClass =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm placeholder:text-slate-400 focus:border-amber-400 focus:outline-none focus:ring-2 focus:ring-amber-200";

export const selectClass =
  "rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm shadow-sm focus:border-amber-400 focus:outline-none focus:ring-2 focus:ring-amber-200";

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-medium text-slate-600">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-400">{hint}</span>}
    </label>
  );
}

export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
}: {
  tabs: { id: T; label: string; count?: number; tone?: "red" | "amber" }[];
  value: T;
  onChange: (id: T) => void;
}) {
  return (
    <div className="flex gap-1 overflow-x-auto border-b border-slate-200">
      {tabs.map((tab) => {
        const active = tab.id === value;
        const countTone =
          tab.tone === "red"
            ? "bg-red-100 text-red-700"
            : tab.tone === "amber"
              ? "bg-amber-100 text-amber-800"
              : active
                ? "bg-slate-900 text-white"
                : "bg-slate-100 text-slate-600";
        return (
          <button
            key={tab.id}
            onClick={() => onChange(tab.id)}
            className={`-mb-px flex shrink-0 items-center gap-2 border-b-2 px-3 py-2.5 text-sm font-medium transition-colors ${
              active ? "border-amber-500 text-slate-900" : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            {tab.label}
            {tab.count !== undefined && (
              <span className={`rounded-full px-1.5 text-[11px] font-semibold ${countTone}`}>{tab.count}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}

export function Segmented<T extends string>({
  options,
  value,
  onChange,
}: {
  options: { id: T; label: string }[];
  value: T;
  onChange: (id: T) => void;
}) {
  return (
    <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5">
      {options.map((option) => (
        <button
          key={option.id}
          onClick={() => onChange(option.id)}
          className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
            option.id === value ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

// ---------- tables ----------

export function Table({ children }: { children: ReactNode }) {
  return (
    <div className="scroll-thin overflow-x-auto">
      <table className="w-full text-left text-sm">{children}</table>
    </div>
  );
}

export function Th({ children, className = "" }: { children?: ReactNode; className?: string }) {
  return (
    <th
      className={`whitespace-nowrap border-b border-slate-200 bg-slate-50/80 px-4 py-2.5 text-xs font-medium text-slate-500 ${className}`}
    >
      {children}
    </th>
  );
}

export function Td({ children, className = "" }: { children?: ReactNode; className?: string }) {
  return <td className={`border-b border-slate-100 px-4 py-3 align-middle ${className}`}>{children}</td>;
}

/** A thin bar for "x of y" amounts. */
export function Meter({ value, max, className = "bg-emerald-500" }: { value: number; max: number; className?: string }) {
  const pct = max > 0 ? Math.min(100, Math.round((value / max) * 100)) : 0;
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
      <div className={`h-full rounded-full ${className}`} style={{ width: `${pct}%` }} />
    </div>
  );
}
