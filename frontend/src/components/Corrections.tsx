// Officer corrections (optional task): mark the system's verdict on an account as wrong.
// The server checks who may correct what; a correction only changes UNCLEAR verdicts later.

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import type { CaseDetail } from "../api/types";
import { Button, clock, ErrorNote } from "./ui";

type Says = "NOT_A_MULE" | "IS_A_MULE";
const SAID: Record<Says, string> = { NOT_A_MULE: "not a mule", IS_A_MULE: "a mule" };

// What an officer can say against each system verdict.
function choices(role: string | undefined): Says[] {
  if (role === "MULE") return ["NOT_A_MULE"];
  if (role === "HONEST") return ["IS_A_MULE"];
  return ["NOT_A_MULE", "IS_A_MULE"];
}

export default function Corrections({ detail }: { detail: CaseDetail }) {
  const queryClient = useQueryClient();
  // Accounts shown as "an account at BANK" are masked for this officer and cannot be corrected.
  const accounts = detail.money_map.nodes.filter((node) => !node.id.startsWith("an account"));
  const [account, setAccount] = useState("");
  const [says, setSays] = useState<Says>("NOT_A_MULE");
  const [reason, setReason] = useState("");
  const options = choices(accounts.find((node) => node.id === account)?.role);
  const chosenSays = options.includes(says) ? says : options[0];

  const correct = useMutation({
    mutationFn: () =>
      api.post(`/cases/${detail.case_uid}/corrections`, { account_id: account, says: chosenSays, reason }),
    onSuccess: () => {
      setReason("");
      void queryClient.invalidateQueries({ queryKey: ["case", detail.case_uid] });
    },
  });

  return (
    <div className="space-y-3 text-sm">
      {detail.corrections.length > 0 && (
        <ul className="space-y-1">
          {detail.corrections.map((row, index) => (
            <li key={`${row.account_id}-${index}`}>
              <span className="font-mono text-xs text-slate-400">{clock(row.created_at)}</span> Officer at {row.bank}:{" "}
              <span className="font-mono">{row.account_id}</span> is {SAID[row.says]} (the system said{" "}
              {row.code_verdict}). <span className="text-slate-500">{row.reason}</span>
              {row.applied_later && (
                <span className="ml-1 rounded bg-emerald-100 px-1.5 text-xs text-emerald-800">applied in a later case</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {accounts.length === 0 ? (
        <p className="text-slate-400">No traced account to correct yet.</p>
      ) : (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            correct.mutate();
          }}
        >
          <label className="flex flex-col text-xs text-slate-500">
            Account
            <select className="rounded border px-2 py-1 text-sm" value={account} onChange={(e) => setAccount(e.target.value)}>
              <option value="">Choose…</option>
              {accounts.map((node) => (
                <option key={node.id} value={node.id}>
                  {node.id} · {node.bank} · system says {node.role}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col text-xs text-slate-500">
            It is
            <select className="rounded border px-2 py-1 text-sm" value={chosenSays} onChange={(e) => setSays(e.target.value as Says)}>
              {options.map((option) => (
                <option key={option} value={option}>
                  {SAID[option]}
                </option>
              ))}
            </select>
          </label>
          <label className="flex min-w-64 flex-1 flex-col text-xs text-slate-500">
            Why
            <input
              className="rounded border px-2 py-1 text-sm"
              value={reason}
              maxLength={500}
              onChange={(e) => setReason(e.target.value)}
              placeholder="What your bank knows about this account"
            />
          </label>
          <Button type="submit" disabled={!account || reason.trim().length < 3 || correct.isPending}>
            Mark the decision wrong
          </Button>
        </form>
      )}
      {correct.error && <ErrorNote error={correct.error} />}
      <p className="text-xs text-slate-400">
        A correction is kept with the account's bank, type and signals. In later cases it changes only an UNCLEAR
        verdict on a similar account; it never creates a freeze basis or raises an amount.
      </p>
    </div>
  );
}
