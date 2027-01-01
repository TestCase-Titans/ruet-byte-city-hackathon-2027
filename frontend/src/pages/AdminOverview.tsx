// The admin's home: activity across all banks, what failed, bank status and LLM cost.

import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { api, LIVE_MS } from "../api/client";
import type { BankRow, Me, Overview } from "../api/types";
import CaseTable from "../components/CaseTable";
import { ActivityIcon, ArrowRightIcon, CheckIcon, CoinIcon, CpuIcon, FolderIcon, UsersIcon } from "../components/icons";
import {
  BankTag,
  Callout,
  Card,
  clock,
  EmptyState,
  ErrorNote,
  humanize,
  Mono,
  PageHeader,
  Pill,
  Stat,
  Table,
  taka,
  Td,
  Th,
  usd,
} from "../components/ui";
import { BANKS, bankInfo } from "../lib/banks";
import { isOpen, useCases, useOfficers } from "../lib/queries";

const ADMIN: Me = { user_uid: "", email: "", role: "ADMIN", bank: null, status: "APPROVED", bank_status: null };

export default function AdminOverview() {
  const overview = useQuery({
    queryKey: ["overview"],
    queryFn: () => api.get<Overview>("/admin/overview"),
    refetchInterval: LIVE_MS,
  });
  const banks = useQuery({ queryKey: ["banks"], queryFn: () => api.get<BankRow[]>("/admin/banks"), refetchInterval: 15000 });
  const cases = useCases();
  const officers = useOfficers(ADMIN);

  const data = overview.data;
  const rows = cases.data ?? [];
  const open = rows.filter(isOpen);
  const urgent = open.filter((row) => row.urgency.level === "HIGH");
  const stolen = rows.reduce((sum, row) => sum + row.stolen, 0);
  const saved = rows.reduce((sum, row) => sum + row.frozen_permanent, 0);
  const pending = (officers.data ?? []).filter((row) => row.status === "PENDING");
  const perBank = data?.cases_per_bank ?? {};
  const maxPerBank = Math.max(1, ...Object.values(perBank));
  const failures = data?.failed_actions ?? [];
  const refused = data?.refused_freezes ?? [];
  const activeRuns = (data?.runs ?? []).filter((run) => run.state === "OPEN");
  const totalCost = data?.llm_cost_usd_total ?? 0;

  return (
    <>
      <PageHeader
        title="Overview"
        subtitle="Activity across every subscribed bank. The AI handles all cases by itself; this is where you watch it work."
        actions={
          activeRuns.length > 0 ? (
            <span className="inline-flex items-center gap-2 rounded-lg bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200">
              <span className="live-dot h-2 w-2 rounded-full bg-emerald-500" />
              {activeRuns.length} run{activeRuns.length > 1 ? "s" : ""} in progress
            </span>
          ) : undefined
        }
      />
      <ErrorNote error={overview.error ?? cases.error} />

      {pending.length > 0 && (
        <Callout tone="warn" icon={<UsersIcon className="h-5 w-5" />} title={`${pending.length} officer${pending.length > 1 ? "s" : ""} waiting for approval`}>
          {pending.map((row) => `${row.email} (${row.bank})`).join(", ")}.{" "}
          <Link to="/banks" className="font-medium underline">
            Review requests
          </Link>
        </Callout>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Open cases" value={open.length} hint={`${urgent.length} urgent · ${rows.length} in total`} icon={<FolderIcon />} tone="sky" />
        <Stat label="Stolen money traced" value={taka(stolen)} hint="from bank records, not claims" icon={<CoinIcon />} tone="red" />
        <Stat
          label="Saved by permanent freeze"
          value={taka(saved)}
          valueClass="text-emerald-700"
          hint={stolen > 0 ? `${Math.round((saved / stolen) * 100)}% of the stolen money` : "nothing stolen yet"}
          icon={<CheckIcon />}
          tone="emerald"
        />
        <Stat
          label="LLM cost, all cases"
          value={usd(totalCost)}
          hint={rows.length > 0 ? `≈ ${usd(totalCost / rows.length, 5)} per case · reference price` : "estimated at a reference price"}
          icon={<CpuIcon />}
          tone="violet"
        />
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card
          title="Banks"
          subtitle="Subscription status and case load"
          padded={false}
          right={
            <Link to="/banks" className="inline-flex items-center gap-1 text-xs font-medium text-amber-700 hover:text-amber-600">
              Manage <ArrowRightIcon className="h-3.5 w-3.5" />
            </Link>
          }
        >
          <ul className="divide-y divide-slate-100">
            {BANKS.map((bank) => {
              const row = banks.data?.find((b) => b.bank === bank.id);
              const count = perBank[bank.id] ?? 0;
              return (
                <li key={bank.id} className="px-5 py-3">
                  <div className="flex items-center gap-2">
                    <span className={`h-2 w-2 rounded-full ${bank.dot}`} />
                    <span className="flex-1 text-sm font-medium text-slate-800">{bank.name}</span>
                    <Pill value={row?.status ?? "NO_PORTAL"} label={row ? undefined : "No portal yet"} />
                  </div>
                  <div className="mt-2 flex items-center gap-3">
                    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                      <div className={`h-full rounded-full ${bank.bar}`} style={{ width: `${(count / maxPerBank) * 100}%` }} />
                    </div>
                    <span className="w-16 text-right text-xs tabular-nums text-slate-500">
                      {count} case{count === 1 ? "" : "s"}
                    </span>
                  </div>
                  {row && <div className="mt-1 text-[11px] text-slate-400">{row.approved_officers} approved officer{row.approved_officers === 1 ? "" : "s"}</div>}
                </li>
              );
            })}
          </ul>
        </Card>

        <Card className="xl:col-span-2" title="Urgent and unsure cases" padded={false} right={
          <Link to="/cases" className="inline-flex items-center gap-1 text-xs font-medium text-amber-700 hover:text-amber-600">
            All cases <ArrowRightIcon className="h-3.5 w-3.5" />
          </Link>
        }>
          <CaseTable
            compact
            rows={open.filter((row) => row.urgency.level !== "LOW").slice(0, 7)}
            emptyTitle="Nothing needs attention"
            emptyHint="Every open case is being handled with confidence."
          />
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card
          title="What failed or is uncertain"
          subtitle="Requests a bank did not answer, or that may or may not have worked"
          padded={false}
          right={failures.length > 0 ? <Pill value="FAILED" label={`${failures.length}`} /> : undefined}
        >
          {failures.length === 0 ? (
            <EmptyState title="Nothing failed" hint="Every request got a clear answer." icon={<CheckIcon className="h-5 w-5" />} />
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>When</Th>
                  <Th>Action</Th>
                  <Th>Account</Th>
                  <Th>State</Th>
                  <Th>Error</Th>
                </tr>
              </thead>
              <tbody>
                {failures.map((row, index) => (
                  <tr key={index}>
                    <Td className="whitespace-nowrap text-xs text-slate-500">{new Date(row.created_at).toLocaleTimeString("en-GB")}</Td>
                    <Td className="text-xs font-medium">{humanize(row.type)}</Td>
                    <Td>{row.account_id ? <Mono>{row.account_id}</Mono> : "–"}</Td>
                    <Td>
                      <Pill value={row.state} />
                    </Td>
                    <Td className="text-xs text-red-700">{row.error ?? "–"}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>

        <Card title="Freezes refused or ended" subtitle="A bank said no, or a temporary hold ran out" padded={false}>
          {refused.length === 0 ? (
            <EmptyState title="None" hint="No freeze was refused or lapsed." icon={<CheckIcon className="h-5 w-5" />} />
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Bank</Th>
                  <Th>Account</Th>
                  <Th className="text-right">Amount</Th>
                  <Th>State</Th>
                </tr>
              </thead>
              <tbody>
                {refused.map((row, index) => (
                  <tr key={index}>
                    <Td>
                      <BankTag bank={row.bank} />
                    </Td>
                    <Td>
                      <Mono>{row.account_id}</Mono>
                    </Td>
                    <Td className="text-right tabular-nums">{taka(row.amount)}</Td>
                    <Td>
                      <Pill value={row.state} />
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Runs" subtitle="Each play of a problem, kept apart" padded={false}>
          {(data?.runs ?? []).length === 0 ? (
            <EmptyState title="No runs yet" icon={<ActivityIcon className="h-5 w-5" />} />
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Run</Th>
                  <Th>Problem</Th>
                  <Th>Ends (city)</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody>
                {(data?.runs ?? []).map((run) => (
                  <tr key={run.run_uid}>
                    <Td className="font-medium">{run.city_run_id}</Td>
                    <Td className="text-xs text-slate-500">{run.source_id}</Td>
                    <Td className="text-xs text-slate-500">{clock(run.ends_at_city)}</Td>
                    <Td>
                      <Pill value={run.status_city ?? run.state} />
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>

        <Card title="LLM cost by case" subtitle="Estimated at a reference price; free-tier spend is 0" padded={false}>
          <CostList />
        </Card>
      </div>
    </>
  );
}

/** Per-case cost needs the case detail; the list shows what the summary has and links to each case. */
function CostList() {
  const cases = useCases();
  const rows = (cases.data ?? []).slice(0, 8);
  if (rows.length === 0) return <EmptyState title="No cases yet" icon={<CpuIcon className="h-5 w-5" />} />;
  return (
    <ul className="divide-y divide-slate-100">
      {rows.map((row) => (
        <CostRow key={row.case_uid} caseUid={row.case_uid} label={row.city_case_id} bank={row.victim_bank} />
      ))}
    </ul>
  );
}

function CostRow({ caseUid, label, bank }: { caseUid: string; label: string | null; bank: string | null }) {
  const detail = useQuery({
    queryKey: ["case-cost", caseUid],
    queryFn: () => api.get<{ llm_cost_usd: number }>(`/cases/${caseUid}`),
    staleTime: 30000,
  });
  return (
    <li>
      <Link to={`/cases/${caseUid}`} className="flex items-center gap-3 px-5 py-2.5 hover:bg-slate-50">
        <span className="font-mono text-[13px] font-semibold">{label ?? "–"}</span>
        {bank && <span className={`h-1.5 w-1.5 rounded-full ${bankInfo(bank).dot}`} />}
        <span className="ml-auto text-sm tabular-nums text-slate-700">
          {detail.data ? usd(detail.data.llm_cost_usd) : "…"}
        </span>
      </Link>
    </li>
  );
}

