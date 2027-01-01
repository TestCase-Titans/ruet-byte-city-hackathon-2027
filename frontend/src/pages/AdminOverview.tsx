import { useQuery } from "@tanstack/react-query";

import { api, LIVE_MS } from "../api/client";
import type { Overview } from "../api/types";
import { Card, clock, ErrorNote, Pill, taka } from "../components/ui";

export default function AdminOverview() {
  const overview = useQuery({
    queryKey: ["overview"],
    queryFn: () => api.get<Overview>("/admin/overview"),
    refetchInterval: LIVE_MS,
  });
  const data = overview.data;

  return (
    <>
      <ErrorNote error={overview.error} />
      <div className="grid gap-4 md:grid-cols-3">
        <Card title="LLM cost, all cases">
          <p className="text-2xl font-semibold">${(data?.llm_cost_usd_total ?? 0).toFixed(4)}</p>
          <p className="text-xs text-slate-500">estimated at a reference price</p>
        </Card>
        <Card title="Cases per bank">
          <ul className="text-sm">
            {Object.entries(data?.cases_per_bank ?? {}).map(([bank, count]) => (
              <li key={bank} className="flex justify-between"><span>{bank}</span><span>{count}</span></li>
            ))}
          </ul>
        </Card>
        <Card title="Runs">
          <ul className="space-y-1 text-sm">
            {(data?.runs ?? []).map((run) => (
              <li key={run.run_uid} className="flex items-center justify-between gap-2">
                <span>{run.city_run_id} <span className="text-xs text-slate-400">{run.source_id}</span></span>
                <span className="text-xs text-slate-500">ends {clock(run.ends_at_city)}</span>
                <Pill value={run.status_city ?? run.state} />
              </li>
            ))}
          </ul>
        </Card>
      </div>
      <Card title="What failed or is uncertain">
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase text-slate-500">
            <tr><th>When</th><th>Action</th><th>Account</th><th>State</th><th>Error</th></tr>
          </thead>
          <tbody>
            {(data?.failed_actions ?? []).map((row, index) => (
              <tr key={index} className="border-t border-slate-100">
                <td>{new Date(row.created_at).toLocaleTimeString()}</td><td>{row.type}</td>
                <td className="font-mono">{row.account_id ?? "–"}</td><td><Pill value={row.state} /></td>
                <td className="text-red-700">{row.error}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {data?.failed_actions.length === 0 && <p className="text-sm text-slate-400">Nothing failed.</p>}
      </Card>
      <Card title="Freezes a bank refused, or that ended">
        <ul className="text-sm">
          {(data?.refused_freezes ?? []).map((row, index) => (
            <li key={index}>{row.bank} {row.account_id}: {taka(row.amount)} <Pill value={row.state} /></li>
          ))}
        </ul>
        {data?.refused_freezes.length === 0 && <p className="text-sm text-slate-400">None.</p>}
      </Card>
    </>
  );
}
