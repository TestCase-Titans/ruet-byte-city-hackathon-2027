import { useQuery } from "@tanstack/react-query";

import { api, LIVE_MS } from "../api/client";
import type { FreezeRow } from "../api/types";
import { Card, clock, ErrorNote, Pill, taka } from "../components/ui";

export default function Freezes() {
  const freezes = useQuery({
    queryKey: ["freezes"],
    queryFn: () => api.get<FreezeRow[]>("/freezes"),
    refetchInterval: LIVE_MS,
  });
  return (
    <Card title="Freezes at your bank" right={<span className="text-xs text-slate-400">temporary ones need attention</span>}>
      <ErrorNote error={freezes.error} />
      <table className="w-full text-sm">
        <thead className="text-left text-xs uppercase text-slate-500">
          <tr><th className="py-2">Freeze</th><th>Bank</th><th>Account</th><th>Amount</th><th>Basis</th><th>State</th><th>Ends (city)</th></tr>
        </thead>
        <tbody>
          {(freezes.data ?? []).map((row) => (
            <tr key={row.freeze_id} className="border-t border-slate-100">
              <td className="py-2 font-mono">{row.freeze_id}</td><td>{row.bank}</td>
              <td className="font-mono">{row.account_id}</td><td>{taka(row.amount)}</td><td>{row.basis}</td>
              <td><Pill value={row.state} /></td><td>{clock(row.expires_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}
