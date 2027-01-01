import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../api/client";
import type { BankRow, OfficerRow } from "../api/types";
import { Button, Card, ErrorNote, Pill } from "../components/ui";

export default function Banks() {
  const queryClient = useQueryClient();
  const banks = useQuery({ queryKey: ["banks"], queryFn: () => api.get<BankRow[]>("/admin/banks") });
  const officers = useQuery({ queryKey: ["officers"], queryFn: () => api.get<OfficerRow[]>("/admin/users") });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["banks"] });
    queryClient.invalidateQueries({ queryKey: ["officers"] });
  };
  const bankAction = useMutation({
    mutationFn: ({ bank, action }: { bank: string; action: string }) => api.post(`/admin/banks/${bank}/${action}`),
    onSuccess: refresh,
  });
  const userAction = useMutation({
    mutationFn: ({ uid, action }: { uid: string; action: string }) => api.post(`/admin/users/${uid}/${action}`),
    onSuccess: refresh,
  });

  return (
    <>
      <Card title="Banks">
        <ErrorNote error={banks.error ?? bankAction.error} />
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase text-slate-500">
            <tr><th className="py-2">Bank</th><th>Status</th><th>Approved officers</th><th /></tr>
          </thead>
          <tbody>
            {(banks.data ?? []).map((row) => (
              <tr key={row.bank} className="border-t border-slate-100">
                <td className="py-2 font-medium">{row.bank}</td>
                <td><Pill value={row.status} /></td>
                <td>{row.approved_officers}</td>
                <td className="space-x-2 text-right">
                  {row.status !== "APPROVED" && (
                    <Button onClick={() => bankAction.mutate({ bank: row.bank, action: "approve" })}>Approve</Button>
                  )}
                  {row.status === "APPROVED" && (
                    <Button tone="danger" onClick={() => bankAction.mutate({ bank: row.bank, action: "suspend" })}>
                      Suspend
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-xs text-slate-500">
          Suspending a bank closes its portal at once. The AI keeps handling its cases.
        </p>
      </Card>
      <Card title="Officers">
        <ErrorNote error={officers.error ?? userAction.error} />
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase text-slate-500">
            <tr><th className="py-2">Email</th><th>Bank</th><th>Status</th><th /></tr>
          </thead>
          <tbody>
            {(officers.data ?? []).map((row) => (
              <tr key={row.user_uid} className="border-t border-slate-100">
                <td className="py-2">{row.email}</td><td>{row.bank}</td><td><Pill value={row.status} /></td>
                <td className="space-x-2 text-right">
                  {row.status === "PENDING" && (
                    <>
                      <Button onClick={() => userAction.mutate({ uid: row.user_uid, action: "approve" })}>Approve</Button>
                      <Button tone="plain" onClick={() => userAction.mutate({ uid: row.user_uid, action: "reject" })}>
                        Reject
                      </Button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}
