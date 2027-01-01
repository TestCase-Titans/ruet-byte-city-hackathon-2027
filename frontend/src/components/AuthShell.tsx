// The frame for the sign-in, sign-up and waiting screens: product story on the left, form on the right.

import type { ReactNode } from "react";

import { BANKS } from "../lib/banks";
import { ClockIcon, LinkIcon, ShieldIcon, SunIcon } from "./icons";

const POINTS = [
  {
    icon: <ClockIcon className="h-4 w-4" />,
    title: "Works through every message by itself",
    text: "Bangla, Banglish or English. No case waits for a click.",
  },
  {
    icon: <LinkIcon className="h-4 w-4" />,
    title: "Follows the money across banks",
    text: "Traces stolen money bank by bank and asks the right bank to freeze it.",
  },
  {
    icon: <ShieldIcon className="h-4 w-4" />,
    title: "Every step recorded, every rule named",
    text: "Each freeze cites the bank document that allows it, with its evidence.",
  },
];

export default function AuthShell({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-full lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden overflow-hidden bg-slate-950 p-12 text-slate-300 lg:flex lg:flex-col">
        <div className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-amber-500/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-32 -left-16 h-80 w-80 rounded-full bg-amber-300/10 blur-3xl" />

        <div className="relative flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-amber-300 to-amber-500 text-slate-950">
            <SunIcon className="h-5 w-5" />
          </div>
          <div>
            <div className="text-lg font-semibold text-white">Golden Hour</div>
            <div className="text-xs text-slate-500">Cross-bank fraud response for Byte City</div>
          </div>
        </div>

        <div className="relative mt-auto max-w-lg">
          <h2 className="text-3xl font-semibold leading-tight tracking-tight text-white">
            Stolen money moves in minutes.
            <br />
            <span className="text-amber-400">We move faster.</span>
          </h2>
          <p className="mt-4 text-sm leading-relaxed text-slate-400">
            One service that every bank subscribes to. The AI investigates each case wherever the money goes; this
            portal lets your officers see, understand and manage what it did.
          </p>
          <ul className="mt-8 space-y-4">
            {POINTS.map((point) => (
              <li key={point.title} className="flex gap-3">
                <div className="mt-0.5 rounded-lg bg-slate-800 p-2 text-amber-400">{point.icon}</div>
                <div>
                  <div className="text-sm font-medium text-slate-100">{point.title}</div>
                  <div className="text-xs text-slate-500">{point.text}</div>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <div className="relative mt-10 flex flex-wrap gap-2">
          {BANKS.map((bank) => (
            <span
              key={bank.id}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-900 px-2.5 py-1 text-xs text-slate-400"
            >
              <span className={`h-1.5 w-1.5 rounded-full ${bank.dot}`} /> {bank.name}
            </span>
          ))}
        </div>
      </div>

      <div className="flex items-center justify-center bg-white px-6 py-12">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-2 lg:hidden">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-amber-300 to-amber-500 text-slate-950">
              <SunIcon className="h-4 w-4" />
            </div>
            <span className="font-semibold">Golden Hour</span>
          </div>
          {children}
        </div>
      </div>
    </div>
  );
}
