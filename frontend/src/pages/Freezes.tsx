import { useState } from "react";

import type { Me } from "../api/types";
import { SnowIcon } from "../components/icons";
import {
  BankTag,
  Card,
  clock,
  EmptyState,
  ErrorNote,
  LoadingRows,
  Mono,
  PageHeader,
  Pill,
  Stat,
  Table,
  taka,
  Tabs,
  Td,
  Th,
} from "../components/ui";
import { isHolding, isTemporary, useFreezes } from "../lib/queries";

type View = "temporary" | "holding" | "ended" | "all";

export default function Freezes({ me }: { me: Me }) {
  const freezes = useFreezes();
  const [view, setView] = useState<View>("holding");
  const rows = freezes.data ?? [];

  const temporary = rows.filter(isTemporary);
  const holding = rows.filter(isHolding);
  const ended = rows.filter((row) => !isHolding(row) && !isTemporary(row));
  const shown = { temporary, holding, ended, all: rows }[view];
  const sum = (list: typeof rows) => list.reduce((total, row) => total + row.amount, 0);

  return (
    <>
      <PageHeader
        title="Freezes"
        subtitle={
          me.role === "ADMIN"
            ? "Every freeze the AI asked for, at every bank, with the rule that allowed it."
            : `Freezes on accounts at ${me.bank}, with the rule that allowed each one.`
        }
      />
      <ErrorNote error={freezes.error} />
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Frozen permanently" value={taka(sum(rows.filter((r) => r.state === "ACTIVE_PERM")))} valueClass="text-emerald-700" icon={<SnowIcon />} tone="emerald" />
        <Stat
          label="Temporary holds"
          value={taka(sum(temporary))}
          valueClass="text-amber-700"
          hint={`${temporary.length} end by themselves unless confirmed`}
          icon={<SnowIcon />}
          tone="amber"
        />
        <Stat label="Refused, lapsed or released" value={ended.length} hint="see the case for the bank's reason" icon={<SnowIcon />} />
      </div>
      <Card padded={false}>
        <div className="px-5 pt-1">
          <Tabs
            value={view}
            onChange={setView}
            tabs={[
              { id: "holding", label: "Holding money", count: holding.length },
              { id: "temporary", label: "Temporary", count: temporary.length, tone: temporary.length ? "amber" : undefined },
              { id: "ended", label: "Ended", count: ended.length },
              { id: "all", label: "All", count: rows.length },
            ]}
          />
        </div>
        {freezes.isLoading ? (
          <LoadingRows />
        ) : shown.length === 0 ? (
          <EmptyState title="No freezes here" icon={<SnowIcon className="h-5 w-5" />} />
        ) : (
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
              {shown.map((row, index) => (
                <tr key={row.freeze_id ?? index} className={isTemporary(row) ? "bg-amber-50/40" : ""}>
                  <Td>
                    <Mono>{row.freeze_id ?? "–"}</Mono>
                  </Td>
                  <Td>
                    <BankTag bank={row.bank} />
                  </Td>
                  <Td>
                    <Mono>{row.account_id}</Mono>
                  </Td>
                  <Td className="text-right font-medium tabular-nums">{taka(row.amount)}</Td>
                  <Td>{row.basis ? <Mono>{row.basis}</Mono> : "–"}</Td>
                  <Td>
                    <Pill value={row.state} />
                  </Td>
                  <Td className="text-xs text-slate-500">{clock(row.expires_at)}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </>
  );
}
