// Small shared building blocks for every page.

import type { ReactNode } from "react";

export function Card({ title, children, right }: { title?: string; children: ReactNode; right?: ReactNode }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      {(title || right) && (
        <div className="mb-3 flex items-center justify-between">
          {title && <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">{title}</h2>}
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

const URGENCY_STYLE: Record<string, string> = {
  HIGH: "bg-red-100 text-red-800 border-red-300",
  MEDIUM: "bg-amber-100 text-amber-800 border-amber-300",
  LOW: "bg-slate-100 text-slate-600 border-slate-300",
};

export function UrgencyBadge({ level, why }: { level: string; why?: string }) {
  return (
    <span
      title={why}
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-semibold ${URGENCY_STYLE[level] ?? URGENCY_STYLE.LOW}`}
    >
      {level === "HIGH" ? "Urgent" : level === "MEDIUM" ? "Unsure" : "Normal"}
      {why ? <span className="ml-1 font-normal">· {why}</span> : null}
    </span>
  );
}

const STATE_STYLE: Record<string, string> = {
  RECOVERED: "bg-emerald-100 text-emerald-800",
  PARTIAL: "bg-lime-100 text-lime-800",
  LOST: "bg-rose-100 text-rose-800",
  REJECTED: "bg-slate-200 text-slate-700",
  RELEASED: "bg-sky-100 text-sky-800",
  RELEASE_REFUSED: "bg-slate-200 text-slate-700",
  DUPLICATE: "bg-slate-200 text-slate-700",
  ACTIVE_PERM: "bg-emerald-100 text-emerald-800",
  ACTIVE_TEMP: "bg-amber-100 text-amber-800",
  CONFIRMING: "bg-amber-100 text-amber-800",
  LAPSED: "bg-rose-100 text-rose-800",
  REJECTED_FREEZE: "bg-rose-100 text-rose-800",
};

export function Pill({ value }: { value: string | null | undefined }) {
  if (!value) return null;
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-medium ${STATE_STYLE[value] ?? "bg-slate-100 text-slate-700"}`}>
      {value.replaceAll("_", " ")}
    </span>
  );
}

export function taka(amount: number | null | undefined): string {
  return amount === null || amount === undefined ? "–" : `${amount.toLocaleString("en-IN")} Tk`;
}

export function clock(iso: string | null | undefined): string {
  if (!iso) return "–";
  const date = new Date(iso);
  return date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Dhaka" });
}

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return <p className="rounded bg-red-50 p-2 text-sm text-red-700">{String((error as Error).message ?? error)}</p>;
}

export function Button(props: React.ButtonHTMLAttributes<HTMLButtonElement> & { tone?: "primary" | "danger" | "plain" }) {
  const { tone = "primary", className = "", ...rest } = props;
  const tones = {
    primary: "bg-slate-900 text-white hover:bg-slate-700",
    danger: "bg-red-600 text-white hover:bg-red-500",
    plain: "border border-slate-300 bg-white text-slate-700 hover:bg-slate-100",
  };
  return (
    <button
      {...rest}
      className={`rounded px-3 py-1.5 text-sm font-medium disabled:opacity-50 ${tones[tone]} ${className}`}
    />
  );
}
