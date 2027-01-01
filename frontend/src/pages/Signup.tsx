import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import { Button, ErrorNote } from "../components/ui";

const BANKS = [
  ["BCB", "Byte City Bank"],
  ["DOEL", "Doel Wallet"],
  ["NEON", "Neon Bank"],
  ["OHB", "Old Harbour Bank"],
  ["SKY", "Skyline Bank"],
];

export default function Signup() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [bank, setBank] = useState("BCB");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await api.post("/auth/signup", { email, password, bank });
      setDone(true);
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div className="mx-auto mt-24 max-w-sm rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      <h1 className="mb-4 text-xl font-bold">Bank officer sign-up</h1>
      {done ? (
        <p className="text-sm">
          Thank you. Your account waits for approval by the Golden Hour admin.{" "}
          <Link className="underline" to="/">Back to sign-in</Link>
        </p>
      ) : (
        <form onSubmit={submit} className="space-y-3">
          <select className="w-full rounded border px-3 py-2" value={bank} onChange={(e) => setBank(e.target.value)}>
            {BANKS.map(([id, name]) => (
              <option key={id} value={id}>{name}</option>
            ))}
          </select>
          <input className="w-full rounded border px-3 py-2" type="email" placeholder="Work email" value={email}
            onChange={(e) => setEmail(e.target.value)} required />
          <input className="w-full rounded border px-3 py-2" type="password" placeholder="Password (8 or more characters)"
            minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} required />
          <ErrorNote error={error} />
          <Button type="submit" className="w-full">Request access</Button>
        </form>
      )}
    </div>
  );
}
