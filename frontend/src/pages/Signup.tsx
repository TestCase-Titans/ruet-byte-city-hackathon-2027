import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import AuthShell from "../components/AuthShell";
import { CheckIcon } from "../components/icons";
import { Button, ErrorNote, Field, inputClass } from "../components/ui";
import { BANKS } from "../lib/banks";

export default function Signup() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [bank, setBank] = useState("BCB");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.post("/auth/signup", { email, password, bank });
      setDone(true);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <AuthShell>
        <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
          <CheckIcon className="h-6 w-6" />
        </div>
        <h1 className="text-2xl font-semibold tracking-tight">Request sent</h1>
        <p className="mt-2 text-sm text-slate-500">
          Your {BANKS.find((b) => b.id === bank)?.name} officer account now waits for the Golden Hour admin. Sign in
          any time to check; you will see your bank's cases as soon as it is approved.
        </p>
        <Link to="/" className="mt-6 inline-block text-sm font-medium text-amber-700 hover:text-amber-600">
          ← Back to sign in
        </Link>
      </AuthShell>
    );
  }

  return (
    <AuthShell>
      <h1 className="text-2xl font-semibold tracking-tight">Request access</h1>
      <p className="mt-1 text-sm text-slate-500">For fraud officers of a Byte City bank.</p>
      <form onSubmit={submit} className="mt-8 space-y-4">
        <Field label="Your bank">
          <div className="grid grid-cols-1 gap-1.5">
            {BANKS.map((option) => (
              <label
                key={option.id}
                className={`flex cursor-pointer items-center gap-3 rounded-lg border px-3 py-2 text-sm transition-colors ${
                  bank === option.id ? "border-amber-400 bg-amber-50 ring-1 ring-amber-300" : "border-slate-200 hover:bg-slate-50"
                }`}
              >
                <input
                  type="radio"
                  name="bank"
                  value={option.id}
                  checked={bank === option.id}
                  onChange={() => setBank(option.id)}
                  className="sr-only"
                />
                <span className={`h-2 w-2 rounded-full ${option.dot}`} />
                <span className="flex-1 font-medium text-slate-800">{option.name}</span>
                <span className="font-mono text-xs text-slate-400">{option.id}</span>
              </label>
            ))}
          </div>
        </Field>
        <Field label="Work email">
          <input
            className={inputClass}
            type="email"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </Field>
        <Field label="Password" hint="8 or more characters.">
          <input
            className={inputClass}
            type="password"
            autoComplete="new-password"
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </Field>
        <ErrorNote error={error} />
        <Button type="submit" disabled={busy} className="w-full py-2.5">
          {busy ? "Sending…" : "Request access"}
        </Button>
      </form>
      <p className="mt-6 text-sm text-slate-500">
        Already have an account?{" "}
        <Link className="font-medium text-amber-700 hover:text-amber-600" to="/">
          Sign in
        </Link>
      </p>
    </AuthShell>
  );
}
