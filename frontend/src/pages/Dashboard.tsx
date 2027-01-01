// A bank officer's home: what needs attention now, money at stake, and holds about to end.

import { Link } from "react-router-dom";

import type { Me } from "../api/types";
import CaseTable from "../components/CaseTable";
import { AlertIcon, ArrowRightIcon, CoinIcon, FolderIcon, SnowIcon } from "../components/icons";
import { BankTag, Callout, Card, clock, EmptyState, ErrorNote, Mono, PageHeader, Pill, Stat, taka } from "../components/ui";
import { bankName } from "../lib/banks";
import { isHolding, isOpen, isTemporary, useCases, useFreezes } from "../lib/queries";

export default function Dashboard({ me }: { me: Me }) {
  const cases = useCases();
  const freezes = useFreezes();
  const rows = cases.data ?? [];
  const holds = freezes.data ?? [];

  const open = rows.filter(isOpen);
  const urgent = open.filter((row) => row.urgency.level === "HIGH");
  const unsure = open.filter((row) => row.urgency.level === "MEDIUM");
  const stolen = rows.reduce((sum, row) => sum + row.stolen, 0);
  const saved = rows.reduce((sum, row) => sum + row.frozen_permanent, 0);
  const temporary = holds.filter(isTemporary).sort((a, b) => String(a.expires_at).localeCompare(String(b.expires_at)));
  const holdingAtBank = holds.filter((row) => isHolding(row) && row.bank === me.bank).reduce((sum, row) => sum + row.amount, 0);

  return (
    <>
      <PageHeader
        eyebrow={<BankTag bank={me.bank} full />}
        title="Dashboard"
        subtitle="The AI works every case by itself. Here is what it is doing for your bank, and where it is unsure."
      />
      <ErrorNote error={cases.error ?? freezes.error} />

      {urgent.length > 0 && (
        <Callout tone="danger" icon={<AlertIcon className="h-5 w-5" />} title={`${urgent.length} urgent case${urgent.length > 1 ? "s" : ""}`}>
          Money may leave soon or a freeze needs confirming.{" "}
          <Link to="/cases" className="font-medium underline">
            Review them
          </Link>
        </Callout>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat
          label="Open cases"
          value={open.length}
          hint={`${urgent.length} urgent · ${unsure.length} unsure`}
          icon={<FolderIcon />}
          tone="sky"
        />
        <Stat label="Stolen money traced" value={taka(stolen)} hint={`across ${rows.length} cases`} icon={<CoinIcon />} tone="red" />
        <Stat
          label="Saved by permanent freeze"
          value={taka(saved)}
          valueClass="text-emerald-700"
          hint={stolen > 0 ? `${Math.round((saved / stolen) * 100)}% of the stolen money` : "nothing stolen yet"}
          icon={<SnowIcon />}
          tone="emerald"
        />
        <Stat
          label={`Held at ${me.bank}`}
          value={taka(holdingAtBank)}
          hint={`${temporary.length} temporary hold${temporary.length === 1 ? "" : "s"} to confirm`}
          icon={<SnowIcon />}
          tone="amber"
        />
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card
          className="xl:col-span-2"
          padded={false}
          title="Needs attention"
          subtitle="Open cases the system marked urgent or unsure"
          right={
            <Link to="/cases" className="inline-flex items-center gap-1 text-xs font-medium text-amber-700 hover:text-amber-600">
              All cases <ArrowRightIcon className="h-3.5 w-3.5" />
            </Link>
          }
        >
          <CaseTable
            compact
            rows={[...urgent, ...unsure].slice(0, 8)}
            emptyTitle="Nothing needs attention"
            emptyHint="Every open case is being handled with confidence."
          />
        </Card>

        <Card
          padded={false}
          title="Temporary holds"
          subtitle="They end by themselves unless confirmed"
          right={
            <Link to="/freezes" className="inline-flex items-center gap-1 text-xs font-medium text-amber-700 hover:text-amber-600">
              Freezes <ArrowRightIcon className="h-3.5 w-3.5" />
            </Link>
          }
        >
          {temporary.length === 0 ? (
            <EmptyState title="No temporary holds" icon={<SnowIcon className="h-5 w-5" />} />
          ) : (
            <ul className="divide-y divide-slate-100">
              {temporary.slice(0, 8).map((row, index) => (
                <li key={row.freeze_id ?? index} className="flex items-center gap-3 px-5 py-3">
                  <div className="min-w-0 flex-1">
                    <Mono className="font-semibold">{row.account_id}</Mono>
                    <div className="text-xs text-slate-500">
                      {bankName(row.bank)} · ends {clock(row.expires_at)}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-sm font-medium tabular-nums">{taka(row.amount)}</div>
                    <Pill value={row.state} />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card padded={false} title="Recently closed" subtitle="What the AI decided, and how much it saved">
        <CaseTable compact rows={rows.filter((row) => !isOpen(row)).slice(0, 6)} emptyTitle="No closed cases yet" />
      </Card>
    </>
  );
}
