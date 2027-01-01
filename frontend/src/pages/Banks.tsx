import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import type { BankRow, Me } from "../api/types";
import { BankIcon, UsersIcon } from "../components/icons";
import {
  Button,
  Callout,
  Card,
  ConfirmButton,
  EmptyState,
  ErrorNote,
  LoadingRows,
  PageHeader,
  Pill,
  Table,
  Tabs,
  Td,
  Th,
} from "../components/ui";
import { BANKS, bankInfo } from "../lib/banks";
import { useOfficers } from "../lib/queries";

const ADMIN: Me = { user_uid: "", email: "", role: "ADMIN", bank: null, status: "APPROVED", bank_status: null };

type OfficerView = "PENDING" | "APPROVED" | "REJECTED" | "ALL";

export default function Banks() {
  const queryClient = useQueryClient();
  const banks = useQuery({ queryKey: ["banks"], queryFn: () => api.get<BankRow[]>("/admin/banks") });
  const officers = useOfficers(ADMIN);
  const [view, setView] = useState<OfficerView>("PENDING");

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["banks"] });
    void queryClient.invalidateQueries({ queryKey: ["officers"] });
  };
  const bankAction = useMutation({
    mutationFn: ({ bank, action }: { bank: string; action: string }) => api.post(`/admin/banks/${bank}/${action}`),
    onSuccess: refresh,
  });
  const userAction = useMutation({
    mutationFn: ({ uid, action }: { uid: string; action: string }) => api.post(`/admin/users/${uid}/${action}`),
    onSuccess: refresh,
  });

  const all = officers.data ?? [];
  const count = (status: string) => all.filter((row) => row.status === status).length;
  const shown = view === "ALL" ? all : all.filter((row) => row.status === view);

  return (
    <>
      <PageHeader
        title="Banks and officers"
        subtitle="Approve or suspend a bank's portal, and the officers who may sign in to it."
      />
      <Callout tone="info">
        Suspending a bank closes its portal at once. The AI keeps handling that bank's cases either way: no case ever
        waits for a portal.
      </Callout>
      <ErrorNote error={banks.error ?? bankAction.error ?? officers.error ?? userAction.error} />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {BANKS.map((info) => {
          const row = banks.data?.find((b) => b.bank === info.id);
          const busy = bankAction.isPending && bankAction.variables?.bank === info.id;
          return (
            <div key={info.id} className="flex flex-col rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-start justify-between gap-2">
                <div className={`flex h-9 w-9 items-center justify-center rounded-lg ring-1 ring-inset ${info.tag}`}>
                  <BankIcon />
                </div>
                <Pill value={row?.status ?? "NONE"} label={row ? undefined : "No portal"} />
              </div>
              <div className="mt-3 text-sm font-semibold text-slate-900">{info.name}</div>
              <div className="text-xs text-slate-500">
                <span className="font-mono">{info.id}</span> · accounts {info.prefix}…
              </div>
              <div className="mt-3 flex items-center gap-1.5 text-xs text-slate-500">
                <UsersIcon className="h-3.5 w-3.5" />
                {row?.approved_officers ?? 0} approved officer{row?.approved_officers === 1 ? "" : "s"}
              </div>
              <div className="mt-4 flex-1" />
              {row?.status === "APPROVED" ? (
                <ConfirmButton confirmLabel="Suspend portal" onConfirm={() => bankAction.mutate({ bank: info.id, action: "suspend" })}>
                  Suspend
                </ConfirmButton>
              ) : row?.status === "SUSPENDED" ? (
                <Button size="sm" tone="success" disabled={busy} onClick={() => bankAction.mutate({ bank: info.id, action: "reinstate" })}>
                  Reinstate
                </Button>
              ) : row ? (
                <Button size="sm" disabled={busy} onClick={() => bankAction.mutate({ bank: info.id, action: "approve" })}>
                  Approve bank
                </Button>
              ) : (
                <p className="text-xs text-slate-400">Opens when its first officer signs up.</p>
              )}
            </div>
          );
        })}
      </div>

      <Card padded={false} title="Officers" subtitle="Approving a bank's first officer also approves the bank">
        <div className="px-5 pt-1">
          <Tabs
            value={view}
            onChange={setView}
            tabs={[
              { id: "PENDING", label: "Waiting", count: count("PENDING"), tone: count("PENDING") ? "amber" : undefined },
              { id: "APPROVED", label: "Approved", count: count("APPROVED") },
              { id: "REJECTED", label: "Rejected", count: count("REJECTED") },
              { id: "ALL", label: "All", count: all.length },
            ]}
          />
        </div>
        {officers.isLoading ? (
          <LoadingRows />
        ) : shown.length === 0 ? (
          <EmptyState
            title={view === "PENDING" ? "No one is waiting" : "No officers here"}
            hint={view === "PENDING" ? "New sign-up requests appear here." : undefined}
            icon={<UsersIcon className="h-5 w-5" />}
          />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Officer</Th>
                <Th>Bank</Th>
                <Th>Requested</Th>
                <Th>Status</Th>
                <Th className="text-right">Actions</Th>
              </tr>
            </thead>
            <tbody>
              {shown.map((row) => {
                const info = bankInfo(row.bank);
                return (
                  <tr key={row.user_uid}>
                    <Td>
                      <div className="flex items-center gap-3">
                        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold uppercase text-slate-600">
                          {row.email.slice(0, 2)}
                        </div>
                        <span className="font-medium text-slate-800">{row.email}</span>
                      </div>
                    </Td>
                    <Td>
                      <span className="inline-flex items-center gap-1.5 text-sm">
                        <span className={`h-2 w-2 rounded-full ${info.dot}`} /> {info.name}
                      </span>
                    </Td>
                    <Td className="text-xs text-slate-500">
                      {new Date(row.created_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}
                    </Td>
                    <Td>
                      <Pill value={row.status} />
                    </Td>
                    <Td className="text-right">
                      {row.status === "PENDING" && (
                        <span className="inline-flex gap-2">
                          <Button size="sm" tone="success" onClick={() => userAction.mutate({ uid: row.user_uid, action: "approve" })}>
                            Approve
                          </Button>
                          <ConfirmButton confirmLabel="Reject" onConfirm={() => userAction.mutate({ uid: row.user_uid, action: "reject" })}>
                            Reject
                          </ConfirmButton>
                        </span>
                      )}
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
        )}
      </Card>
    </>
  );
}
