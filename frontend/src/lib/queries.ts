// Shared queries, so the sidebar badges, search and pages read one cache.

import { useQuery } from "@tanstack/react-query";

import { api, LIVE_MS } from "../api/client";
import type { CaseSummary, FreezeRow, Me, OfficerRow } from "../api/types";

export function useCases() {
  return useQuery({
    queryKey: ["cases"],
    queryFn: () => api.get<CaseSummary[]>("/cases"),
    refetchInterval: LIVE_MS,
  });
}

export function useFreezes() {
  return useQuery({
    queryKey: ["freezes"],
    queryFn: () => api.get<FreezeRow[]>("/freezes"),
    refetchInterval: LIVE_MS,
  });
}

export function useOfficers(me: Me) {
  return useQuery({
    queryKey: ["officers"],
    queryFn: () => api.get<OfficerRow[]>("/admin/users"),
    enabled: me.role === "ADMIN",
    refetchInterval: 15000,
  });
}

/** Cases that are still being worked on. */
export const isOpen = (row: CaseSummary) => row.state !== "CLOSED";

/** Freezes that still hold money. */
export const isHolding = (row: FreezeRow) => row.state === "ACTIVE_PERM" || row.state === "ACTIVE_TEMP";

export const isTemporary = (row: FreezeRow) => row.state === "ACTIVE_TEMP" || row.state === "CONFIRMING";
