import { useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";

import { api } from "../api/client";
import type { Me } from "../api/types";

export default function Layout({ me, children }: { me: Me; children: ReactNode }) {
  const queryClient = useQueryClient();
  const links =
    me.role === "ADMIN"
      ? [
          ["/admin", "Overview"],
          ["/banks", "Banks and officers"],
          ["/cases", "Cases"],
          ["/freezes", "Freezes"],
          ["/notices", "Notices"],
          ["/documents", "Documents"],
        ]
      : [
          ["/cases", "Cases"],
          ["/freezes", "Freezes"],
          ["/notices", "Notices"],
          ["/documents", "Documents"],
        ];

  async function signOut() {
    await api.post("/auth/logout");
    queryClient.clear();
    window.location.assign("/");
  }

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center gap-6 px-4 py-3">
          <span className="font-bold">Golden Hour</span>
          <nav className="flex flex-wrap gap-1">
            {links.map(([to, label]) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `rounded px-3 py-1.5 text-sm ${isActive ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"}`
                }
              >
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm text-slate-600">
            <span>
              {me.email} · {me.role === "ADMIN" ? "Admin" : `${me.bank} officer`}
            </span>
            <button onClick={signOut} className="rounded border border-slate-300 px-2 py-1 hover:bg-slate-100">
              Sign out
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl space-y-4 px-4 py-6">{children}</main>
    </div>
  );
}
