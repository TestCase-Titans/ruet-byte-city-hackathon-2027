import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api } from "../api/client";
import type { Me, NoticeRow } from "../api/types";
import { Button, Card, ErrorNote } from "../components/ui";

export default function Notices({ me }: { me: Me }) {
  const queryClient = useQueryClient();
  const notices = useQuery({ queryKey: ["notices"], queryFn: () => api.get<NoticeRow[]>("/notices") });
  const [text, setText] = useState("");
  const [bank, setBank] = useState(me.bank ?? "BCB");
  const [editing, setEditing] = useState<string | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["notices"] });

  const save = useMutation({
    mutationFn: () =>
      editing ? api.put(`/notices/${editing}`, { text, bank }) : api.post("/notices", { text, bank }),
    onSuccess: () => {
      setText("");
      setEditing(null);
      refresh();
    },
  });
  const remove = useMutation({ mutationFn: (uid: string) => api.del(`/notices/${uid}`), onSuccess: refresh });

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  return (
    <>
      <Card title={editing ? "Replace a notice" : "Add a notice"}>
        <p className="mb-2 text-xs text-slate-500">
          Notices help answer customers' questions, such as opening hours. They can never allow a freeze.
        </p>
        <form onSubmit={submit} className="space-y-2">
          {me.role === "ADMIN" && (
            <select className="rounded border px-2 py-1 text-sm" value={bank} onChange={(e) => setBank(e.target.value)}>
              {["BCB", "DOEL", "NEON", "OHB", "SKY"].map((id) => <option key={id}>{id}</option>)}
            </select>
          )}
          <textarea className="w-full rounded border p-2 text-sm" rows={3} maxLength={1000} value={text}
            onChange={(e) => setText(e.target.value)} placeholder="On Thursday our branches close at 2 PM." required />
          <ErrorNote error={save.error} />
          <div className="space-x-2">
            <Button type="submit">{editing ? "Replace" : "Add"}</Button>
            {editing && <Button tone="plain" type="button" onClick={() => { setEditing(null); setText(""); }}>Cancel</Button>}
          </div>
        </form>
      </Card>
      <Card title="Notices in use">
        <ul className="space-y-2 text-sm">
          {(notices.data ?? []).map((notice) => (
            <li key={notice.notice_uid} className="flex items-start justify-between gap-3 border-t border-slate-100 pt-2">
              <span><span className="mr-2 text-xs font-semibold text-slate-500">{notice.bank}</span>{notice.text}</span>
              <span className="shrink-0 space-x-2">
                <Button tone="plain" onClick={() => { setEditing(notice.notice_uid); setText(notice.text); setBank(notice.bank); }}>
                  Replace
                </Button>
                <Button tone="danger" onClick={() => remove.mutate(notice.notice_uid)}>Remove</Button>
              </span>
            </li>
          ))}
        </ul>
        {notices.data?.length === 0 && <p className="text-sm text-slate-400">No notices.</p>}
      </Card>
    </>
  );
}
