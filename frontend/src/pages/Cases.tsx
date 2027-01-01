import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import type { Me } from "../api/types";
import CaseTable from "../components/CaseTable";
import { SearchIcon } from "../components/icons";
import { Card, ErrorNote, inputClass, LoadingRows, PageHeader, selectClass, Tabs } from "../components/ui";
import { BANKS } from "../lib/banks";
import { isOpen, useCases } from "../lib/queries";

type View = "attention" | "open" | "closed" | "all";

export default function Cases({ me }: { me: Me }) {
  const cases = useCases();
  const [params, setParams] = useSearchParams();
  const view = (params.get("view") as View) ?? "attention";
  const [query, setQuery] = useState("");
  const [bank, setBank] = useState("");
  const [kind, setKind] = useState("");
  const [run, setRun] = useState("");

  const rows = cases.data ?? [];
  const runs = useMemo(() => Array.from(new Set(rows.map((row) => row.run.city_run_id).filter(Boolean))) as string[], [rows]);
  const kinds = useMemo(() => Array.from(new Set(rows.map((row) => row.kind))), [rows]);

  const needsAttention = rows.filter((row) => isOpen(row) && row.urgency.level !== "LOW");
  const open = rows.filter(isOpen);
  const closed = rows.filter((row) => !isOpen(row));
  const byView = { attention: needsAttention, open, closed, all: rows }[view] ?? rows;

  const q = query.trim().toLowerCase();
  const shown = byView.filter(
    (row) =>
      (!bank || row.banks_involved.includes(bank)) &&
      (!kind || row.kind === kind) &&
      (!run || row.run.city_run_id === run) &&
      (!q ||
        [row.city_case_id, row.case_uid, row.outcome, row.urgency.why]
          .filter(Boolean)
          .some((field) => String(field).toLowerCase().includes(q))),
  );

  const setView = (next: View) => setParams(next === "attention" ? {} : { view: next }, { replace: true });
  const filtered = Boolean(q || bank || kind || run);

  return (
    <>
      <PageHeader
        title="Cases"
        subtitle={
          me.role === "ADMIN"
            ? "Every case the AI opened, across all banks. Urgent and unsure ones come first."
            : `Cases that involve ${me.bank}: your customers, and accounts at your bank that stolen money reached.`
        }
      />
      <ErrorNote error={cases.error} />
      <Card padded={false}>
        <div className="px-5 pt-2">
          <Tabs
            value={view}
            onChange={setView}
            tabs={[
              { id: "attention", label: "Needs attention", count: needsAttention.length, tone: needsAttention.length ? "red" : undefined },
              { id: "open", label: "Open", count: open.length },
              { id: "closed", label: "Closed", count: closed.length },
              { id: "all", label: "All", count: rows.length },
            ]}
          />
        </div>
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-5 py-3">
          <div className="relative min-w-56 flex-1">
            <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              className={`${inputClass} pl-9`}
              placeholder="Search by case id, outcome or reason"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          {me.role === "ADMIN" && (
            <select className={selectClass} value={bank} onChange={(e) => setBank(e.target.value)}>
              <option value="">All banks</option>
              {BANKS.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          )}
          <select className={selectClass} value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">All kinds</option>
            {kinds.map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
          {runs.length > 1 && (
            <select className={selectClass} value={run} onChange={(e) => setRun(e.target.value)}>
              <option value="">All runs</option>
              {runs.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          )}
          {filtered && (
            <button
              className="text-xs font-medium text-slate-500 hover:text-slate-800"
              onClick={() => {
                setQuery("");
                setBank("");
                setKind("");
                setRun("");
              }}
            >
              Clear filters
            </button>
          )}
          <span className="ml-auto text-xs text-slate-400">
            {shown.length} of {rows.length}
          </span>
        </div>
        {cases.isLoading ? (
          <LoadingRows />
        ) : (
          <CaseTable
            rows={shown}
            emptyTitle={view === "attention" && !filtered ? "Nothing needs attention" : "No matching cases"}
            emptyHint={
              view === "attention" && !filtered
                ? "The AI is handling every open case with confidence. Check Open or All to see them."
                : "Try another tab or clear the filters."
            }
          />
        )}
      </Card>
    </>
  );
}
