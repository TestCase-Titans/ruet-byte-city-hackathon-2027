import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { api, LIVE_MS } from "../api/client";
import type { CaseSummary } from "../api/types";
import { Card, clock, ErrorNote, Pill, taka, UrgencyBadge } from "../components/ui";

export default function Cases() {
  const cases = useQuery({
    queryKey: ["cases"],
    queryFn: () => api.get<CaseSummary[]>("/cases"),
    refetchInterval: LIVE_MS,
  });

  return (
    <Card title="Cases" right={<span className="text-xs text-slate-400">Urgent first · updates every 3 s</span>}>
      <ErrorNote error={cases.error} />
      <table className="w-full text-sm">
        <thead className="text-left text-xs uppercase text-slate-500">
          <tr>
            <th className="py-2">Case</th>
            <th>Run</th>
            <th>Opened (city)</th>
            <th>Banks</th>
            <th>Stolen</th>
            <th>Frozen</th>
            <th>State</th>
            <th>Attention</th>
          </tr>
        </thead>
        <tbody>
          {(cases.data ?? []).map((row) => (
            <tr key={row.case_uid} className="border-t border-slate-100 hover:bg-slate-50">
              <td className="py-2">
                <Link className="font-medium underline" to={`/cases/${row.case_uid}`}>
                  {row.city_case_id ?? "–"}
                </Link>{" "}
                <span className="text-xs text-slate-400">{row.kind}</span>
                {row.linked_count > 0 && (
                  <span
                    className="ml-1 rounded bg-violet-100 px-1.5 text-xs text-violet-800"
                    title="Stolen money of another case reached the same account"
                  >
                    linked {row.linked_count}
                  </span>
                )}
              </td>
              <td>{row.run.city_run_id}</td>
              <td>{clock(row.opened_at_city)}</td>
              <td>{row.banks_involved.join(", ")}</td>
              <td>{taka(row.stolen)}</td>
              <td>{taka(row.frozen_permanent)}</td>
              <td>
                <Pill value={row.outcome ?? row.state} />
              </td>
              <td>{row.state !== "CLOSED" && <UrgencyBadge level={row.urgency.level} why={row.urgency.why} />}</td>
            </tr>
          ))}
          {cases.data?.length === 0 && (
            <tr>
              <td colSpan={8} className="py-6 text-center text-slate-400">No cases yet.</td>
            </tr>
          )}
        </tbody>
      </table>
    </Card>
  );
}
