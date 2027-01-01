import { api } from "../api/client";
import type { Me } from "../api/types";

export default function Pending({ me }: { me: Me }) {
  const suspended = me.bank_status === "SUSPENDED";
  async function signOut() {
    await api.post("/auth/logout");
    window.location.assign("/");
  }
  return (
    <div className="mx-auto mt-24 max-w-md rounded-lg border border-slate-200 bg-white p-6 text-sm shadow-sm">
      <h1 className="mb-2 text-lg font-bold">{suspended ? "Access suspended" : "Waiting for approval"}</h1>
      <p className="mb-4 text-slate-600">
        {suspended
          ? `${me.bank}'s portal access is suspended. The service keeps handling its cases; only the portal is closed.`
          : `Your ${me.bank} officer account waits for the Golden Hour admin to approve it. You will see nothing until then.`}
      </p>
      <button onClick={signOut} className="rounded border border-slate-300 px-3 py-1.5 hover:bg-slate-100">
        Sign out
      </button>
    </div>
  );
}
