// The app shell: a sidebar with role-based navigation and live counts, and a top bar
// with page context, a live indicator and a quick case search (Ctrl+K).

import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { Me } from "../api/types";
import { bankInfo } from "../lib/banks";
import { isOpen, isTemporary, useCases, useFreezes, useOfficers } from "../lib/queries";
import {
  BankIcon,
  BookIcon,
  FolderIcon,
  GridIcon,
  LogoutIcon,
  MegaphoneIcon,
  MenuIcon,
  SearchIcon,
  ShieldIcon,
  SnowIcon,
  SunIcon,
  XIcon,
} from "./icons";
import { BankTag, Pill, UrgencyBadge } from "./ui";

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  badge?: number;
  badgeTone?: "red" | "amber";
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

const PAGE_TITLES: [string, string][] = [
  ["/admin", "Overview"],
  ["/dashboard", "Dashboard"],
  ["/banks", "Banks and officers"],
  ["/cases/", "Case"],
  ["/cases", "Cases"],
  ["/freezes", "Freezes"],
  ["/notices", "Notices"],
  ["/documents", "Bank documents"],
];

export default function Layout({ me, children }: { me: Me; children: ReactNode }) {
  const queryClient = useQueryClient();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const isAdmin = me.role === "ADMIN";

  const cases = useCases();
  const freezes = useFreezes();
  const officers = useOfficers(me);

  const urgentOpen = (cases.data ?? []).filter((row) => isOpen(row) && row.urgency.level === "HIGH").length;
  const openCount = (cases.data ?? []).filter(isOpen).length;
  const tempHolds = (freezes.data ?? []).filter(isTemporary).length;
  const pendingOfficers = (officers.data ?? []).filter((row) => row.status === "PENDING").length;

  useEffect(() => setMobileOpen(false), [location.pathname]);

  const groups: NavGroup[] = isAdmin
    ? [
        {
          title: "Admin",
          items: [
            { to: "/admin", label: "Overview", icon: <GridIcon /> },
            {
              to: "/banks",
              label: "Banks & officers",
              icon: <BankIcon />,
              badge: pendingOfficers,
              badgeTone: "amber",
            },
          ],
        },
        {
          title: "Operations",
          items: [
            {
              to: "/cases",
              label: "Cases",
              icon: <FolderIcon />,
              badge: urgentOpen || openCount,
              badgeTone: urgentOpen ? "red" : undefined,
            },
            { to: "/freezes", label: "Freezes", icon: <SnowIcon />, badge: tempHolds, badgeTone: "amber" },
          ],
        },
        {
          title: "Knowledge",
          items: [
            { to: "/notices", label: "Notices", icon: <MegaphoneIcon /> },
            { to: "/documents", label: "Bank documents", icon: <BookIcon /> },
          ],
        },
      ]
    : [
        {
          title: "Work",
          items: [
            { to: "/dashboard", label: "Dashboard", icon: <GridIcon /> },
            {
              to: "/cases",
              label: "Cases",
              icon: <FolderIcon />,
              badge: urgentOpen || openCount,
              badgeTone: urgentOpen ? "red" : undefined,
            },
            { to: "/freezes", label: "Freezes", icon: <SnowIcon />, badge: tempHolds, badgeTone: "amber" },
          ],
        },
        {
          title: "Your bank",
          items: [
            { to: "/notices", label: "Notices", icon: <MegaphoneIcon /> },
            { to: "/documents", label: "Bank documents", icon: <BookIcon /> },
          ],
        },
      ];

  async function signOut() {
    await api.post("/auth/logout");
    queryClient.clear();
    window.location.assign("/");
  }

  const title = PAGE_TITLES.find(([prefix]) => location.pathname.startsWith(prefix))?.[1] ?? "";

  const sidebar = (
    <div className="flex h-full flex-col border-r border-slate-200 bg-white text-slate-600">
      <div className="flex items-center gap-3 px-5 py-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-amber-300 to-amber-500 text-slate-950 shadow-sm shadow-amber-500/30">
          <SunIcon className="h-5 w-5" />
        </div>
        <div className="leading-tight">
          <div className="text-[15px] font-semibold text-slate-900">Golden Hour</div>
          <div className="text-[11px] text-slate-400">Cross-bank fraud response</div>
        </div>
      </div>

      <div className="mx-3 mb-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5">
        <div className="text-[11px] uppercase tracking-wider text-slate-400">
          {isAdmin ? "Workspace" : "Bank portal"}
        </div>
        <div className="mt-0.5 flex items-center gap-2 text-sm font-medium text-slate-900">
          {isAdmin ? (
            <>
              <ShieldIcon className="h-4 w-4 text-amber-500" /> Admin panel
            </>
          ) : (
            <>
              <span className={`h-2 w-2 rounded-full ${bankInfo(me.bank).dot}`} /> {bankInfo(me.bank).name}
            </>
          )}
        </div>
      </div>

      <nav className="sidebar-scroll flex-1 space-y-5 overflow-y-auto px-3 py-2">
        {groups.map((group) => (
          <div key={group.title}>
            <div className="px-2 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              {group.title}
            </div>
            <ul className="space-y-0.5">
              {group.items.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    className={({ isActive }) =>
                      `group flex items-center gap-3 rounded-lg px-2.5 py-2 text-sm transition-colors ${
                        isActive
                          ? "bg-emerald-50 font-medium text-emerald-900 ring-1 ring-inset ring-emerald-200"
                          : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <span className={isActive ? "text-emerald-600" : "text-slate-400 group-hover:text-slate-600"}>
                          {item.icon}
                        </span>
                        <span className="flex-1">{item.label}</span>
                        {item.badge ? (
                          <span
                            className={`min-w-5 rounded-full px-1.5 py-px text-center text-[11px] font-semibold ${
                              item.badgeTone === "red"
                                ? "bg-red-500 text-white"
                                : item.badgeTone === "amber"
                                  ? "bg-amber-400 text-slate-950"
                                  : "bg-slate-200 text-slate-700"
                            }`}
                          >
                            {item.badge}
                          </span>
                        ) : null}
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      <div className="border-t border-slate-200 p-3">
        <div className="flex items-center gap-3 rounded-lg px-2 py-2">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold uppercase text-slate-600">
            {me.email.slice(0, 2)}
          </div>
          <div className="min-w-0 flex-1 leading-tight">
            <div className="truncate text-sm text-slate-800" title={me.email}>
              {me.email}
            </div>
            <div className="text-[11px] text-slate-400">{isAdmin ? "Administrator" : `${me.bank} fraud officer`}</div>
          </div>
          <button
            onClick={signOut}
            title="Sign out"
            className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <LogoutIcon />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex h-full">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">{sidebar}</aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/30" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 shadow-xl">{sidebar}</aside>
          <button
            className="absolute left-[19rem] top-4 rounded-full bg-white p-2 text-slate-700 shadow"
            onClick={() => setMobileOpen(false)}
          >
            <XIcon />
          </button>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur lg:px-8">
          <button
            className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
            onClick={() => setMobileOpen(true)}
          >
            <MenuIcon className="h-5 w-5" />
          </button>
          <div className="hidden text-sm text-slate-500 sm:block">
            {isAdmin ? "Admin" : me.bank} <span className="mx-1 text-slate-300">/</span>
            <span className="font-medium text-slate-800">{title}</span>
          </div>
          <div className="ml-auto flex items-center gap-3">
            <QuickSearch />
            <LiveIndicator failing={Boolean(cases.error)} />
          </div>
        </header>
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 lg:px-8 lg:py-8">{children}</div>
        </main>
      </div>
    </div>
  );
}

function LiveIndicator({ failing }: { failing: boolean }) {
  return (
    <span
      title={failing ? "The server did not answer the last refresh" : "Pages refresh every 3 seconds"}
      className={`hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset sm:inline-flex ${
        failing ? "bg-red-50 text-red-700 ring-red-200" : "bg-emerald-50 text-emerald-700 ring-emerald-200"
      }`}
    >
      <span className={`live-dot h-1.5 w-1.5 rounded-full ${failing ? "bg-red-500" : "bg-emerald-500"}`} />
      {failing ? "Offline" : "Live"}
    </span>
  );
}

/** Jump to a case by its id, kind or bank. Ctrl+K or / focuses it. */
function QuickSearch() {
  const navigate = useNavigate();
  const cases = useCases();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [cursor, setCursor] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const typing = ["INPUT", "TEXTAREA", "SELECT"].includes((event.target as HTMLElement)?.tagName);
      if ((event.key === "k" && (event.ctrlKey || event.metaKey)) || (event.key === "/" && !typing)) {
        event.preventDefault();
        inputRef.current?.focus();
        setOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    const rows = cases.data ?? [];
    const found = q
      ? rows.filter((row) =>
          [row.city_case_id, row.case_uid, row.kind, row.run.city_run_id, row.outcome, row.state, ...row.banks_involved]
            .filter(Boolean)
            .some((field) => String(field).toLowerCase().includes(q)),
        )
      : rows.filter(isOpen);
    return found.slice(0, 8);
  }, [cases.data, query]);

  function go(index: number) {
    const row = matches[index];
    if (!row) return;
    navigate(`/cases/${row.case_uid}`);
    setQuery("");
    setOpen(false);
    inputRef.current?.blur();
  }

  return (
    <div className="relative">
      <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-sm focus-within:border-amber-400 focus-within:bg-white focus-within:ring-2 focus-within:ring-amber-200">
        <SearchIcon className="h-4 w-4 text-slate-400" />
        <input
          ref={inputRef}
          value={query}
          onChange={(event) => {
            setQuery(event.target.value);
            setCursor(0);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown") setCursor((c) => Math.min(c + 1, matches.length - 1));
            if (event.key === "ArrowUp") setCursor((c) => Math.max(c - 1, 0));
            if (event.key === "Enter") go(cursor);
            if (event.key === "Escape") inputRef.current?.blur();
          }}
          placeholder="Find a case…"
          className="w-36 bg-transparent placeholder:text-slate-400 focus:outline-none sm:w-56"
        />
        <kbd className="hidden rounded border border-slate-200 bg-white px-1.5 text-[10px] font-medium text-slate-400 sm:inline">
          Ctrl K
        </kbd>
      </div>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-[22rem] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl">
          <div className="border-b border-slate-100 px-3 py-2 text-[11px] font-medium uppercase tracking-wide text-slate-400">
            {query ? `${matches.length} match${matches.length === 1 ? "" : "es"}` : "Open cases"}
          </div>
          {matches.length === 0 ? (
            <div className="px-3 py-4 text-sm text-slate-400">No case matches “{query}”.</div>
          ) : (
            <ul className="max-h-80 overflow-y-auto py-1">
              {matches.map((row, index) => (
                <li key={row.case_uid}>
                  <button
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => go(index)}
                    onMouseEnter={() => setCursor(index)}
                    className={`flex w-full items-center gap-2 px-3 py-2 text-left text-sm ${index === cursor ? "bg-slate-50" : ""}`}
                  >
                    <span className="font-mono text-xs font-semibold text-slate-800">{row.city_case_id ?? "–"}</span>
                    <span className="text-xs text-slate-400">{row.kind}</span>
                    <span className="ml-auto flex items-center gap-1">
                      {row.victim_bank && <BankTag bank={row.victim_bank} />}
                      {isOpen(row) ? (
                        <UrgencyBadge level={row.urgency.level} compact />
                      ) : (
                        <Pill value={row.outcome ?? row.state} />
                      )}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
