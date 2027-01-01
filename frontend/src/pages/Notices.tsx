import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api } from "../api/client";
import type { Me, NoticeRow } from "../api/types";
import { MegaphoneIcon, PencilIcon, PlusIcon } from "../components/icons";
import {
  BankTag,
  Button,
  Callout,
  Card,
  ConfirmButton,
  EmptyState,
  ErrorNote,
  Field,
  inputClass,
  LoadingRows,
  PageHeader,
  selectClass,
} from "../components/ui";
import { BANKS } from "../lib/banks";

export default function Notices({ me }: { me: Me }) {
  const queryClient = useQueryClient();
  const notices = useQuery({ queryKey: ["notices"], queryFn: () => api.get<NoticeRow[]>("/notices") });
  const [text, setText] = useState("");
  const [bank, setBank] = useState(me.bank ?? "BCB");
  const [editing, setEditing] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["notices"] });

  const save = useMutation({
    mutationFn: () => (editing ? api.put(`/notices/${editing}`, { text, bank }) : api.post("/notices", { text, bank })),
    onSuccess: () => {
      setText("");
      setEditing(null);
      void refresh();
    },
  });
  const remove = useMutation({ mutationFn: (uid: string) => api.del(`/notices/${uid}`), onSuccess: refresh });

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  const rows = (notices.data ?? []).filter((row) => !filter || row.bank === filter);

  return (
    <>
      <PageHeader
        title="Notices"
        subtitle="Short messages your bank writes itself, such as opening hours. The AI uses them in its next answer, with no new deployment."
      />
      <Callout tone="warn">Notices only help answer questions. They can never allow a freeze: only the bank documents can.</Callout>

      <div className="grid gap-6 xl:grid-cols-[24rem_1fr]">
        <Card title={editing ? "Replace a notice" : "Add a notice"} className="h-fit">
          <form onSubmit={submit} className="space-y-4">
            {me.role === "ADMIN" && (
              <Field label="Bank">
                <select className={`${selectClass} w-full`} value={bank} onChange={(e) => setBank(e.target.value)}>
                  {BANKS.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </Field>
            )}
            <Field label="Notice" hint={`${text.length}/1000 · Bangla or English`}>
              <textarea
                className={inputClass}
                rows={5}
                maxLength={1000}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="On Thursday our branches close at 2 PM."
                required
              />
            </Field>
            <ErrorNote error={save.error} />
            <div className="flex gap-2">
              <Button type="submit" disabled={save.isPending || !text.trim()}>
                {editing ? <PencilIcon /> : <PlusIcon />} {editing ? "Replace notice" : "Add notice"}
              </Button>
              {editing && (
                <Button
                  tone="ghost"
                  type="button"
                  onClick={() => {
                    setEditing(null);
                    setText("");
                  }}
                >
                  Cancel
                </Button>
              )}
            </div>
          </form>
        </Card>

        <Card
          padded={false}
          title="Notices in use"
          subtitle={`${rows.length} notice${rows.length === 1 ? "" : "s"}`}
          right={
            me.role === "ADMIN" ? (
              <select className={selectClass} value={filter} onChange={(e) => setFilter(e.target.value)}>
                <option value="">All banks</option>
                {BANKS.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            ) : undefined
          }
        >
          <ErrorNote error={notices.error ?? remove.error} />
          {notices.isLoading ? (
            <LoadingRows />
          ) : rows.length === 0 ? (
            <EmptyState title="No notices yet" hint="Add one on the left." icon={<MegaphoneIcon className="h-5 w-5" />} />
          ) : (
            <ul className="divide-y divide-slate-100">
              {rows.map((notice) => (
                <li
                  key={notice.notice_uid}
                  className={`flex items-start gap-4 px-5 py-4 ${editing === notice.notice_uid ? "bg-amber-50/50" : ""}`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 text-xs text-slate-400">
                      <BankTag bank={notice.bank} />
                      {new Date(notice.created_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}
                    </div>
                    <p className="mt-1.5 whitespace-pre-wrap text-sm text-slate-800">{notice.text}</p>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    <Button
                      size="sm"
                      tone="plain"
                      onClick={() => {
                        setEditing(notice.notice_uid);
                        setText(notice.text);
                        setBank(notice.bank);
                      }}
                    >
                      Replace
                    </Button>
                    <ConfirmButton confirmLabel="Remove" onConfirm={() => remove.mutate(notice.notice_uid)}>
                      Remove
                    </ConfirmButton>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
