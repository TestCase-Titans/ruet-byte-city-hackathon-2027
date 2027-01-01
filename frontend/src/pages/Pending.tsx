import { api } from "../api/client";
import type { Me } from "../api/types";
import AuthShell from "../components/AuthShell";
import { AlertIcon, ClockIcon } from "../components/icons";
import { Button } from "../components/ui";
import { bankName } from "../lib/banks";

export default function Pending({ me }: { me: Me }) {
  const suspended = me.bank_status === "SUSPENDED";
  const rejected = me.status === "REJECTED";

  async function signOut() {
    await api.post("/auth/logout");
    window.location.assign("/");
  }

  const steps = [
    { label: "Account requested", done: true },
    { label: "Approved by the Golden Hour admin", done: me.status === "APPROVED" },
    { label: `${bankName(me.bank)} portal open`, done: me.bank_status === "APPROVED" },
  ];

  return (
    <AuthShell>
      <div
        className={`mb-4 flex h-12 w-12 items-center justify-center rounded-full ${
          suspended || rejected ? "bg-red-50 text-red-600" : "bg-amber-50 text-amber-600"
        }`}
      >
        {suspended || rejected ? <AlertIcon className="h-6 w-6" /> : <ClockIcon className="h-6 w-6" />}
      </div>
      <h1 className="text-2xl font-semibold tracking-tight">
        {suspended ? "Portal suspended" : rejected ? "Request not approved" : "Waiting for approval"}
      </h1>
      <p className="mt-2 text-sm text-slate-500">
        {suspended
          ? `${bankName(me.bank)}'s portal access is suspended. The service keeps handling your bank's cases; only the portal is closed.`
          : rejected
            ? "The Golden Hour admin did not approve this account. Contact them if you think this is a mistake."
            : `Your ${bankName(me.bank)} officer account waits for the Golden Hour admin. You will see nothing until then.`}
      </p>

      {!suspended && !rejected && (
        <ol className="mt-6 space-y-3">
          {steps.map((step, index) => (
            <li key={step.label} className="flex items-center gap-3 text-sm">
              <span
                className={`flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold ${
                  step.done ? "bg-emerald-500 text-white" : "bg-slate-100 text-slate-500"
                }`}
              >
                {index + 1}
              </span>
              <span className={step.done ? "text-slate-800" : "text-slate-500"}>{step.label}</span>
            </li>
          ))}
        </ol>
      )}

      <div className="mt-6 rounded-lg bg-slate-50 p-3 text-xs text-slate-500">Signed in as {me.email}</div>
      <div className="mt-4 flex gap-2">
        <Button tone="plain" onClick={() => window.location.reload()}>
          Check again
        </Button>
        <Button tone="ghost" onClick={signOut}>
          Sign out
        </Button>
      </div>
    </AuthShell>
  );
}
