// One case, step by step: what happened to the money, what the system decided and why,
// what it is unsure about, and what it cost.

import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api, LIVE_MS } from "../api/client";
import type { CaseDetail, Me, Step } from "../api/types";
import Corrections from "../components/Corrections";
import { AlertIcon, ChevronLeftIcon, CoinIcon, CpuIcon, LinkIcon, MessageIcon, SnowIcon } from "../components/icons";
import MoneyMap from "../components/MoneyMap";
import {
  BankTag,
  Callout,
  Card,
  clock,
  EmptyState,
  ErrorNote,
  inputClass,
  Meter,
  Mono,
  PageHeader,
  Pill,
  Skeleton,
  Stat,
  Table,
  taka,
  Tabs,
  Td,
  Th,
  UrgencyBadge,
  usd,
} from "../components/ui";
import { bankName } from "../lib/banks";

const STEP_STYLE: Record<string, { dot: string; label: string; text: string }> = {
  MESSAGE: { dot: "bg-slate-400", label: "Message", text: "text-slate-600" },
  LLM: { dot: "bg-fuchsia-500", label: "LLM", text: "text-fuchsia-700" },
  TRACE: { dot: "bg-violet-500", label: "Trace", text: "text-violet-700" },
  DECISION: { dot: "bg-indigo-500", label: "Decision", text: "text-indigo-700" },
  ACTION: { dot: "bg-sky-500", label: "Action", text: "text-sky-700" },
  RESULT: { dot: "bg-emerald-500", label: "Result", text: "text-emerald-700" },
  CORRECTION: { dot: "bg-amber-500", label: "Correction", text: "text-amber-700" },
  CLOSE: { dot: "bg-slate-900", label: "Closed", text: "text-slate-900" },
};
const styleOf = (type: string) => STEP_STYLE[type] ?? { dot: "bg-slate-300", label: type, text: "text-slate-600" };

type TabId = "timeline" | "money" | "freezes" | "messages" | "linked" | "corrections";

export default function CasePage({ me }: { me: Me }) {
  const { caseUid } = useParams();
  const detail = useQuery({
    queryKey: ["case", caseUid],
    queryFn: () => api.get<CaseDetail>(`/cases/${caseUid}`),
    refetchInterval: LIVE_MS,
  });
  const [tab, setTab] = useState<TabId>("timeline");

  if (detail.error) {
    return (
      <>
        <BackLink />
        <ErrorNote error={detail.error} />
      </>
    );
  }
  const c = detail.data;
  if (!c) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <div className="grid gap-4 md:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
        <Skeleton className="h-96" />
      </div>
    );
  }

  const open = c.state !== "CLOSED";
  const openDoubts = c.doubts.filter((d) => !d.resolved);
  const lastDecision = [...c.steps].reverse().find((step) => step.type === "DECISION" || step.type === "CLOSE");
  const savedPct = c.money.stolen_proven > 0 ? Math.round((c.money.frozen_permanent / c.money.stolen_proven) * 100) : 0;

  const tabs: { id: TabId; label: string; count?: number; tone?: "red" | "amber" }[] = [
    { id: "timeline", label: "Every step", count: c.steps.length },
    { id: "money", label: "Money map", count: c.money_map.nodes.length },
    { id: "freezes", label: "Freezes", count: c.freezes.length },
    { id: "messages", label: "Messages", count: c.callers.length },
  ];
  if (c.linked_cases.length > 0) tabs.push({ id: "linked", label: "Linked cases", count: c.linked_cases.length, tone: "amber" });
  if (c.kind === "THEFT") tabs.push({ id: "corrections", label: "Corrections", count: c.corrections.length });

  return (
    <>
      <BackLink />
      <PageHeader
        eyebrow={
          <span className="flex flex-wrap items-center gap-2">
            {c.kind === "THEFT" ? "Theft case" : c.kind === "RELEASE" ? "Release request" : c.kind} · run {c.run.city_run_id}
            {c.run.source_id && <span className="text-slate-400">({c.run.source_id})</span>}
          </span>
        }
        title={
          <span className="flex flex-wrap items-center gap-3">
            <span className="font-mono">{c.city_case_id ?? "Case"}</span>
            <Pill value={c.outcome ?? c.state} />
            {open && <UrgencyBadge level={c.urgency.level} why={c.urgency.why} />}
          </span>
        }
        actions={
          <div className="flex flex-wrap items-center gap-1.5">
            {c.banks_involved.map((bank) => (
              <BankTag key={bank} bank={bank} />
            ))}
          </div>
        }
      />

      {c.visibility === "OWN_ACCOUNTS" && (
        <Callout tone="info">
          This case started at another bank. You see only what concerns {me.bank}'s accounts; other accounts show as
          “an account at BANK”. The server enforces this.
        </Callout>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat
          label="Stolen (bank records)"
          value={taka(c.money.stolen_proven)}
          hint={c.money.claimed !== null ? `caller claimed ${taka(c.money.claimed)}` : "no amount claimed"}
          icon={<CoinIcon />}
          tone="red"
        />
        <Stat
          label="Frozen permanently"
          value={taka(c.money.frozen_permanent)}
          valueClass="text-emerald-700"
          hint={
            <div className="space-y-1">
              <Meter value={c.money.frozen_permanent} max={c.money.stolen_proven} />
              <span>{savedPct}% of the stolen money is safe</span>
            </div>
          }
          icon={<SnowIcon />}
          tone="emerald"
        />
        <Stat
          label="Held temporarily"
          value={taka(c.money.frozen_temporary)}
          valueClass="text-amber-700"
          hint={c.money.lost_cash_max > 0 ? `up to ${taka(c.money.lost_cash_max)} may be cashed out` : "not yet saved; ends unless confirmed"}
          icon={<SnowIcon />}
          tone="amber"
        />
        <Stat label="LLM cost (estimated)" value={usd(c.llm_cost_usd)} hint="reference price; free-tier spend is 0" icon={<CpuIcon />} tone="violet" />
      </div>

      {openDoubts.length > 0 && (
        <Callout
          tone={openDoubts.some((d) => d.severity === "HIGH") ? "danger" : "warn"}
          icon={<AlertIcon className="h-5 w-5" />}
          title="What the system is unsure about"
        >
          <ul className="mt-1 list-disc space-y-0.5 pl-4">
            {openDoubts.map((doubt) => (
              <li key={doubt.text}>
                {doubt.severity === "HIGH" && <span className="font-semibold">Serious: </span>}
                {doubt.text}
              </li>
            ))}
          </ul>
        </Callout>
      )}

      <div className="grid gap-6 xl:grid-cols-[1fr_20rem]">
        <Card padded={false} className="min-w-0">
          <div className="px-5 pt-1">
            <Tabs tabs={tabs} value={tab} onChange={setTab} />
          </div>
          <div className="p-5">
            {tab === "timeline" && <Timeline steps={c.steps} />}
            {tab === "money" && <MoneyMap nodes={c.money_map.nodes} edges={c.money_map.edges} freezes={c.freezes} />}
            {tab === "freezes" && <FreezeTable detail={c} />}
            {tab === "messages" && <Messages detail={c} />}
            {tab === "linked" && <Linked detail={c} />}
            {tab === "corrections" && <Corrections detail={c} />}
          </div>
        </Card>

        <div className="space-y-4">
          <Card title="Case facts">
            <dl className="space-y-3 text-sm">
              <Fact label="Victim's bank">{c.victim_bank ? bankName(c.victim_bank) : "–"}</Fact>
              <Fact label="Opened (city time)">{clock(c.opened_at_city)}</Fact>
              <Fact label="Closed (city time)">{open ? <span className="text-sky-700">Still open</span> : clock(c.closed_at_city)}</Fact>
              <Fact label="Outcome">{c.outcome ? <Pill value={c.outcome} /> : "Not decided yet"}</Fact>
              <Fact label="Callers">{c.callers.length}</Fact>
              <Fact label="Linked cases">{c.linked_cases.length}</Fact>
              <Fact label="Your view">{c.visibility === "FULL" ? "Full case" : "Your bank's accounts only"}</Fact>
            </dl>
          </Card>

          {lastDecision && (
            <Card title={lastDecision.type === "CLOSE" ? "Why it closed this way" : "Latest decision"}>
              <p className="text-sm font-medium text-slate-800">{lastDecision.summary}</p>
              {lastDecision.reason && <p className="mt-1.5 text-sm text-slate-600">{lastDecision.reason}</p>}
              {lastDecision.basis && (
                <p className="mt-2 text-xs text-slate-500">
                  Rule: <Link className="font-mono text-amber-700 hover:underline" to="/documents">{lastDecision.basis}</Link>
                </p>
              )}
              <p className="mt-2 text-xs text-slate-400">{clock(lastDecision.city_time)} city time</p>
            </Card>
          )}

          {c.doubts.some((d) => d.resolved) && (
            <Card title="Doubts settled">
              <ul className="space-y-1 text-xs text-slate-500">
                {c.doubts
                  .filter((d) => d.resolved)
                  .map((d) => (
                    <li key={d.text} className="line-through decoration-slate-300">
                      {d.text}
                    </li>
                  ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}

function BackLink() {
  return (
    <Link to="/cases" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800">
      <ChevronLeftIcon /> Cases
    </Link>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-right font-medium text-slate-800">{children}</dd>
    </div>
  );
}

function Timeline({ steps }: { steps: Step[] }) {
  const [types, setTypes] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [newestFirst, setNewestFirst] = useState(false);

  const counts = useMemo(() => {
    const map = new Map<string, number>();
    steps.forEach((step) => map.set(step.type, (map.get(step.type) ?? 0) + 1));
    return Array.from(map.entries());
  }, [steps]);

  const q = query.trim().toLowerCase();
  let shown = steps.filter(
    (step) =>
      (types.length === 0 || types.includes(step.type)) &&
      (!q ||
        [step.summary, step.reason, step.basis, step.result, ...step.evidence]
          .filter(Boolean)
          .some((field) => String(field).toLowerCase().includes(q))),
  );
  if (newestFirst) shown = [...shown].reverse();

  const toggle = (type: string) =>
    setTypes((current) => (current.includes(type) ? current.filter((t) => t !== type) : [...current, type]));

  if (steps.length === 0) return <EmptyState title="No steps recorded yet" />;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {counts.map(([type, count]) => {
          const style = styleOf(type);
          const active = types.includes(type);
          return (
            <button
              key={type}
              onClick={() => toggle(type)}
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition-colors ${
                active ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 bg-white text-slate-600 hover:border-slate-300"
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
              {style.label}
              <span className={active ? "text-slate-300" : "text-slate-400"}>{count}</span>
            </button>
          );
        })}
        {types.length > 0 && (
          <button className="text-xs text-slate-500 hover:text-slate-800" onClick={() => setTypes([])}>
            Show all
          </button>
        )}
        <div className="ml-auto flex items-center gap-2">
          <input
            className={`${inputClass} w-52 py-1.5`}
            placeholder="Search steps, rules, evidence"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button
            className="whitespace-nowrap rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-600 hover:bg-slate-50"
            onClick={() => setNewestFirst((v) => !v)}
          >
            {newestFirst ? "Newest first" : "Oldest first"}
          </button>
        </div>
      </div>

      {shown.length === 0 ? (
        <EmptyState title="No step matches" />
      ) : (
        <ol className="relative">
          {shown.map((step, index) => (
            <StepRow key={`${step.seq}-${step.type}`} step={step} last={index === shown.length - 1} />
          ))}
        </ol>
      )}
    </div>
  );
}

function StepRow({ step, last }: { step: Step; last: boolean }) {
  const style = styleOf(step.type);
  const [result, ...resultRest] = (step.result ?? "").split(":");
  return (
    <li className="relative flex gap-4 pb-5">
      {!last && <span className="absolute left-[4.6rem] top-5 h-full w-px bg-slate-200" />}
      <div className="w-14 shrink-0 pt-0.5 text-right">
        <div className="font-mono text-xs text-slate-500">{clock(step.city_time)}</div>
        <div className="text-[10px] text-slate-300">#{step.seq}</div>
      </div>
      <span className={`relative z-10 mt-1.5 h-3 w-3 shrink-0 rounded-full ring-4 ring-white ${style.dot}`} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`text-[11px] font-semibold uppercase tracking-wide ${style.text}`}>{style.label}</span>
          <span className="text-sm font-medium text-slate-900">{step.summary}</span>
          {step.result && <Pill value={result} />}
        </div>
        {resultRest.length > 0 && resultRest.join(":").trim() && (
          <p className="mt-0.5 text-xs text-slate-500">{resultRest.join(":").trim()}</p>
        )}
        {step.reason && <p className="mt-1 text-sm leading-relaxed text-slate-600">{step.reason}</p>}
        {(step.basis || step.evidence.length > 0) && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            {step.basis && (
              <span className="inline-flex items-center gap-1 rounded-md bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-800 ring-1 ring-inset ring-amber-200">
                rule <span className="font-mono">{step.basis}</span>
              </span>
            )}
            {step.evidence.map((id) => (
              <span key={id} className="rounded-md bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">
                {id}
              </span>
            ))}
          </div>
        )}
        {step.alternatives && step.alternatives.length > 0 && (
          <details className="mt-2 text-xs text-slate-500">
            <summary className="cursor-pointer select-none hover:text-slate-700">
              {step.alternatives.length} option{step.alternatives.length > 1 ? "s" : ""} considered and rejected
            </summary>
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              {step.alternatives.map((alt) => (
                <li key={alt}>{alt}</li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </li>
  );
}

function FreezeTable({ detail }: { detail: CaseDetail }) {
  if (detail.freezes.length === 0) return <EmptyState title="No freeze in this case" icon={<SnowIcon className="h-5 w-5" />} />;
  return (
    <div className="-mx-5 -my-5">
      <Table>
        <thead>
          <tr>
            <Th>Freeze</Th>
            <Th>Bank</Th>
            <Th>Account</Th>
            <Th className="text-right">Amount</Th>
            <Th>Rule</Th>
            <Th>State</Th>
            <Th>Ends (city)</Th>
          </tr>
        </thead>
        <tbody>
          {detail.freezes.map((f, index) => (
            <tr key={f.freeze_id ?? index}>
              <Td>
                <Mono>{f.freeze_id ?? "–"}</Mono>
              </Td>
              <Td>
                <BankTag bank={f.bank} />
              </Td>
              <Td>
                <Mono>{f.account_id}</Mono>
              </Td>
              <Td className="text-right font-medium tabular-nums">{taka(f.amount)}</Td>
              <Td>{f.basis ? <Mono>{f.basis}</Mono> : "–"}</Td>
              <Td>
                <Pill value={f.state} />
              </Td>
              <Td className="text-xs text-slate-500">{clock(f.expires_at)}</Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}

function Messages({ detail }: { detail: CaseDetail }) {
  if (detail.callers.length === 0) return <EmptyState title="No messages you may see" icon={<MessageIcon className="h-5 w-5" />} />;
  return (
    <ul className="space-y-3">
      {detail.callers.map((caller) => (
        <li key={caller.message_id} className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <Mono>{caller.message_id}</Mono>
            <BankTag bank={caller.bank} />
            <span className="rounded bg-white px-1.5 py-0.5 ring-1 ring-slate-200">{caller.language}</span>
            <span className="rounded bg-white px-1.5 py-0.5 ring-1 ring-slate-200">{caller.kind}</span>
            {!caller.is_owner && (
              <span className="rounded bg-amber-50 px-1.5 py-0.5 font-medium text-amber-800 ring-1 ring-amber-200">
                not the account owner
              </span>
            )}
          </div>
          <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{caller.text}</p>
        </li>
      ))}
      <p className="text-xs text-slate-400">
        What a caller writes is a claim, not a fact. The system checks it against bank records before it acts.
      </p>
    </ul>
  );
}

function Linked({ detail }: { detail: CaseDetail }) {
  return (
    <ul className="space-y-2">
      {detail.linked_cases.map((link) => (
        <li key={link.case_uid}>
          <Link
            to={`/cases/${link.case_uid}`}
            className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 p-4 hover:border-amber-300 hover:bg-amber-50/40"
          >
            <LinkIcon className="h-4 w-4 text-violet-500" />
            <span className="font-mono text-sm font-semibold">{link.city_case_id}</span>
            <Pill value={link.outcome ?? link.state} />
            <span className="text-sm text-slate-600">
              stolen money of both cases reached{" "}
              {link.shared_accounts.map((account) => (
                <Mono key={account} className="mr-1 rounded bg-slate-100 px-1">
                  {account}
                </Mono>
              ))}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
