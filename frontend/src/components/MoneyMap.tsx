// Where the stolen money of a case went, bank by bank, and what was frozen (optional task).

import type { FreezeRow, MoneyEdge, MoneyNode } from "../api/types";
import { taka } from "./ui";

const ROLE_STYLE: Record<string, string> = {
  MULE: "border-red-300 bg-red-50",
  UNCLEAR: "border-amber-300 bg-amber-50",
  HONEST: "border-emerald-300 bg-emerald-50",
};

export default function MoneyMap({
  nodes,
  edges,
  freezes,
}: {
  nodes: MoneyNode[];
  edges: MoneyEdge[];
  freezes: FreezeRow[];
}) {
  if (nodes.length === 0) return <p className="text-sm text-slate-400">No trace yet.</p>;
  const banks = Array.from(new Set(nodes.map((node) => node.bank)));
  const frozenAt = (account: string) =>
    freezes
      .filter((f) => f.account_id === account && (f.state === "ACTIVE_PERM" || f.state === "ACTIVE_TEMP"))
      .reduce((sum, f) => sum + f.amount, 0);
  const sources = Array.from(new Set(edges.map((e) => e.from))).filter((from) => !nodes.some((n) => n.id === from));

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-start gap-3">
        {sources.length > 0 && (
          <div className="min-w-40 rounded border border-slate-300 bg-slate-50 p-2 text-xs">
            <div className="font-semibold text-slate-500">Victim</div>
            {sources.map((source) => (
              <div key={source} className="font-mono">{source}</div>
            ))}
          </div>
        )}
        {banks.map((bank) => (
          <div key={bank} className="min-w-48 rounded border border-slate-200 p-2">
            <div className="mb-1 text-xs font-semibold text-slate-500">{bank}</div>
            <div className="space-y-2">
              {nodes
                .filter((node) => node.bank === bank)
                .map((node) => {
                  const frozen = frozenAt(node.id);
                  return (
                    <div key={node.id} className={`rounded border p-2 text-xs ${ROLE_STYLE[node.role] ?? "border-slate-200"}`}>
                      <div className="font-mono font-semibold">{node.id}</div>
                      <div>{node.role}</div>
                      <div>
                        holds {taka(node.s_min)} – {taka(node.s_max)}
                      </div>
                      {frozen > 0 && <div className="font-semibold text-emerald-700">frozen {taka(frozen)}</div>}
                    </div>
                  );
                })}
            </div>
          </div>
        ))}
      </div>
      <table className="w-full text-xs">
        <thead className="text-left text-slate-500">
          <tr>
            <th>From</th>
            <th>To</th>
            <th>Transfer</th>
            <th>Amount</th>
            <th>Stolen in it</th>
          </tr>
        </thead>
        <tbody>
          {edges.map((edge) => (
            <tr key={edge.tx} className="border-t border-slate-100">
              <td className="font-mono">{edge.from}</td>
              <td className="font-mono">{edge.to}</td>
              <td className="font-mono">{edge.tx}</td>
              <td>{taka(edge.amount)}</td>
              <td>
                {taka(edge.stolen_min)} – {taka(edge.stolen_max)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
