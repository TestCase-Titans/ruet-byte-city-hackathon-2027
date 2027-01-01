import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import { api, LIVE_MS } from "../api/client";
import type { CaseDetail, Step } from "../api/types";
import Corrections from "../components/Corrections";
import MoneyMap from "../components/MoneyMap";
import { Card, clock, ErrorNote, Pill, taka, UrgencyBadge } from "../components/ui";

const STEP_STYLE: Record<string, string> = {
  DECISION: "border-l-indigo-500",
  ACTION: "border-l-sky-500",
  RESULT: "border-l-emerald-500",
  TRACE: "border-l-violet-500",
  CLOSE: "border-l-slate-900",
  MESSAGE: "border-l-slate-400",
  LLM: "border-l-fuchsia-500",
  CORRECTION: "border-l-amber-500",
};

function StepRow({ step }: { step: Step }) {
  return (
    <li className={`border-l-4 bg-white py-2 pl-3 ${STEP_STYLE[step.type] ?? "border-l-slate-300"}`}>
      <div className="flex flex-wrap items-baseline gap-2 text-sm">
        <span className="font-mono text-xs text-slate-400">{clock(step.city_time)}</span>
        <span className="text-xs font-semibold text-slate-500">{step.type}</span>
        <span className="font-medium">{step.summary}</span>
        {step.result && <Pill value={step.result.split(":")[0]} />}
        {step.basis && <span className="rounded bg-slate-100 px-1.5 text-xs">basis {step.basis}</span>}
      </div>
      {step.reason && <p className="mt-1 text-xs text-slate-600">{step.reason}</p>}
      {step.alternatives && step.alternatives.length > 0 && (
        <p className="mt-1 text-xs text-slate-500">Rejected: {step.alternatives.join("; ")}</p>
      )}
      {step.evidence.length > 0 && (
        <p className="mt-1 font-mono text-xs text-slate-400">evidence: {step.evidence.join(", ")}</p>
      )}
    </li>
  );
}

export default function CasePage() {
  const { caseUid } = useParams();
  const detail = useQuery({
    queryKey: ["case", caseUid],
    queryFn: () => api.get<CaseDetail>(`/cases/${caseUid}`),
    refetchInterval: LIVE_MS,
  });

  if (detail.error) return <ErrorNote error={detail.error} />;
  const c = detail.data;
  if (!c) return <p className="text-slate-500">Loading…</p>;

  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <Link to="/cases" className="text-sm underline">← Cases</Link>
        <h1 className="text-xl font-bold">
          Case {c.city_case_id} <span className="text-sm font-normal text-slate-500">run {c.run.city_run_id}</span>
        </h1>
        <Pill value={c.outcome ?? c.state} />
        {c.state !== "CLOSED" && <UrgencyBadge level={c.urgency.level} why={c.urgency.why} />}
        {c.visibility === "OWN_ACCOUNTS" && (
          <span className="rounded bg-sky-50 px-2 py-0.5 text-xs text-sky-700">
            Showing only what concerns your bank's accounts
          </span>
        )}
      </div>

      <div className="grid gap-4 md:grid-cols-4">
        <Card title="Stolen (records)"><p className="text-2xl font-semibold">{taka(c.money.stolen_proven)}</p>
          {c.money.claimed !== null && <p className="text-xs text-slate-500">claimed {taka(c.money.claimed)}</p>}</Card>
        <Card title="Frozen permanently"><p className="text-2xl font-semibold text-emerald-700">{taka(c.money.frozen_permanent)}</p></Card>
        <Card title="Held temporarily"><p className="text-2xl font-semibold text-amber-700">{taka(c.money.frozen_temporary)}</p>
          <p className="text-xs text-slate-500">not yet saved</p></Card>
        <Card title="LLM cost (estimated)"><p className="text-2xl font-semibold">${c.llm_cost_usd.toFixed(4)}</p>
          <p className="text-xs text-slate-500">at reference price; free tier spend is 0</p></Card>
      </div>

      {c.doubts.length > 0 && (
        <Card title="What the system is unsure about">
          <ul className="space-y-1 text-sm">
            {c.doubts.map((doubt) => (
              <li
                key={doubt.text}
                className={
                  doubt.resolved
                    ? "text-slate-400 line-through"
                    : doubt.severity === "HIGH"
                      ? "text-red-700"
                      : "text-amber-800"
                }
              >
                {doubt.severity === "HIGH" ? "▲" : "●"} {doubt.text}
                {doubt.resolved && <span className="ml-1 no-underline">(settled)</span>}
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card title="Money map">
        <MoneyMap nodes={c.money_map.nodes} edges={c.money_map.edges} freezes={c.freezes} />
      </Card>

      {c.linked_cases.length > 0 && (
        <Card title="Linked cases">
          <ul className="space-y-1 text-sm">
            {c.linked_cases.map((link) => (
              <li key={link.case_uid}>
                <Link className="font-medium underline" to={`/cases/${link.case_uid}`}>
                  Case {link.city_case_id}
                </Link>{" "}
                <Pill value={link.outcome ?? link.state} /> stolen money of both cases reached{" "}
                <span className="font-mono">{link.shared_accounts.join(", ")}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card title="Freezes">
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase text-slate-500">
            <tr><th>Freeze</th><th>Bank</th><th>Account</th><th>Amount</th><th>Basis</th><th>State</th><th>Ends (city)</th></tr>
          </thead>
          <tbody>
            {c.freezes.map((f, index) => (
              <tr key={f.freeze_id ?? index} className="border-t border-slate-100">
                <td className="font-mono">{f.freeze_id ?? "–"}</td><td>{f.bank}</td>
                <td className="font-mono">{f.account_id}</td><td>{taka(f.amount)}</td><td>{f.basis}</td>
                <td><Pill value={f.state} /></td><td>{clock(f.expires_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {c.callers.length > 0 && (
        <Card title="Messages">
          <ul className="space-y-2 text-sm">
            {c.callers.map((caller) => (
              <li key={caller.message_id}>
                <span className="font-mono text-xs text-slate-400">{caller.message_id} · {caller.bank} · {caller.language}
                  {caller.is_owner ? "" : " · not the owner"}</span>
                <p>{caller.text}</p>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {c.kind === "THEFT" && (
        <Card title="Officer corrections">
          <Corrections detail={c} />
        </Card>
      )}

      <Card title="Every step, in order">
        <ol className="space-y-1">
          {c.steps.map((step) => <StepRow key={`${step.seq}-${step.type}`} step={step} />)}
        </ol>
      </Card>
    </>
  );
}
