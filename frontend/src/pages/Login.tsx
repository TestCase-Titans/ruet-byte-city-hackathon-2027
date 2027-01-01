import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import { Button, ErrorNote } from "../components/ui";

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
    <div className="mx-auto mt-24 max-w-sm rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      <h1 className="mb-1 text-xl font-bold">Golden Hour</h1>
      <p className="mb-4 text-sm text-slate-500">Sign in to the admin panel or your bank's portal.</p>
      <form onSubmit={submit} className="space-y-3">
        <input className="w-full rounded border px-3 py-2" type="email" placeholder="Email" value={email}
          onChange={(e) => setEmail(e.target.value)} required />
        <input className="w-full rounded border px-3 py-2" type="password" placeholder="Password" value={password}
          onChange={(e) => setPassword(e.target.value)} required />
        <ErrorNote error={error} />
        <Button type="submit" disabled={busy} className="w-full">Sign in</Button>
      </form>
      <p className="mt-4 text-sm text-slate-500">
        A bank officer without an account? <Link className="underline" to="/signup">Sign up</Link>
      </p>
    </div>
  );
}
