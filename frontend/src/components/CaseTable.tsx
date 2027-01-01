// The case list used by the Cases page and the dashboards. A whole row opens the case.

import { useNavigate } from "react-router-dom";

import type { CaseSummary } from "../api/types";
import { FolderIcon, LinkIcon } from "./icons";
import { BankTag, clock, EmptyState, Meter, Pill, Table, taka, Td, Th, UrgencyBadge } from "./ui";

export default function CaseTable({
  rows,
  compact = false,
  emptyTitle = "No cases yet",
  emptyHint = "Cases appear here as soon as the AI opens them.",
}: {
  rows: CaseSummary[];
  compact?: boolean;
  emptyTitle?: string;
  emptyHint?: string;
}) {
  const navigate = useNavigate();
  if (rows.length === 0) return <EmptyState title={emptyTitle} hint={emptyHint} icon={<FolderIcon className="h-5 w-5" />} />;

  return (
    <Table>
      <thead>
        <tr>
          <Th>Case</Th>
          {!compact && <Th>Run</Th>}
          <Th>Opened</Th>
          <Th>Banks</Th>
          <Th className="text-right">Stolen</Th>
          <Th>Saved</Th>
          <Th>Status</Th>
          <Th>Attention</Th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const open = row.state !== "CLOSED";
          return (
            <tr
              key={row.case_uid}
              onClick={() => navigate(`/cases/${row.case_uid}`)}
              className={`cursor-pointer transition-colors hover:bg-amber-50/40 ${
                open && row.urgency.level === "HIGH" ? "bg-red-50/30" : ""
              }`}
            >
              <Td>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[13px] font-semibold text-slate-900">{row.city_case_id ?? "–"}</span>
                  {row.linked_count > 0 && (
                    <span
                      title="Stolen money of another case reached the same account"
                      className="inline-flex items-center gap-1 rounded-md bg-violet-50 px-1.5 py-0.5 text-[11px] font-medium text-violet-700 ring-1 ring-inset ring-violet-200"
                    >
                      <LinkIcon className="h-3 w-3" /> {row.linked_count}
                    </span>
                  )}
                </div>
                <div className="text-xs text-slate-400">{row.kind === "THEFT" ? "Theft" : row.kind === "RELEASE" ? "Release request" : row.kind}</div>
              </Td>
              {!compact && (
                <Td>
                  <span className="text-xs text-slate-600">{row.run.city_run_id}</span>
                  {row.run.source_id && <div className="text-[11px] text-slate-400">{row.run.source_id}</div>}
                </Td>
              )}
              <Td className="whitespace-nowrap text-slate-600">{clock(row.opened_at_city)}</Td>
              <Td>
                <div className="flex flex-wrap gap-1">
                  {row.banks_involved.map((bank) => (
                    <BankTag key={bank} bank={bank} />
                  ))}
                </div>
              </Td>
              <Td className="whitespace-nowrap text-right font-medium tabular-nums">{taka(row.stolen)}</Td>
              <Td className="min-w-32">
                <div className="text-xs tabular-nums text-emerald-700">{taka(row.frozen_permanent)}</div>
                {row.stolen > 0 && <Meter value={row.frozen_permanent} max={row.stolen} />}
              </Td>
              <Td>
                <Pill value={row.outcome ?? row.state} />
              </Td>
              <Td className="max-w-64">
                {open ? <UrgencyBadge level={row.urgency.level} why={row.urgency.why} /> : <span className="text-xs text-slate-400">Closed {clock(row.closed_at_city)}</span>}
              </Td>
            </tr>
          );
        })}
      </tbody>
    </Table>
  );
}
