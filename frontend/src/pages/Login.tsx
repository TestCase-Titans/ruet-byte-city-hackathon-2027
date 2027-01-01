import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import AuthShell from "../components/AuthShell";
import { Button, ErrorNote, Field, inputClass } from "../components/ui";

export default function Login() {
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/auth/login", { email, password });
      await queryClient.invalidateQueries({ queryKey: ["me"] });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell>
      <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
      <p className="mt-1 text-sm text-slate-500">To the admin panel, or to your bank's fraud portal.</p>
      <form onSubmit={submit} className="mt-8 space-y-4">
        <Field label="Email">
          <input
            className={inputClass}
            type="email"
            autoComplete="username"
            placeholder="officer@bank.example"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            autoFocus
          />
        </Field>
        <Field label="Password">
          <input
            className={inputClass}
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </Field>
        <ErrorNote error={error} />
        <Button type="submit" disabled={busy} className="w-full py-2.5">
          {busy ? "Signing in…" : "Sign in"}
        </Button>
      </form>
      <div className="mt-8 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm">
        <div className="font-medium text-slate-700">New bank officer?</div>
        <p className="mt-0.5 text-slate-500">
          Request access for your bank. The Golden Hour admin approves it before you see any case.
        </p>
        <Link className="mt-2 inline-block font-medium text-amber-700 hover:text-amber-600" to="/signup">
          Request access →
        </Link>
      </div>
    </AuthShell>
  );
}
