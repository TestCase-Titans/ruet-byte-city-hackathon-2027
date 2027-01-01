import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import type { DocumentRow } from "../api/types";
import { BookIcon, SearchIcon } from "../components/icons";
import { Card, EmptyState, ErrorNote, inputClass, LoadingRows, PageHeader, Pill, Segmented, Skeleton } from "../components/ui";

type Standing = "IN_FORCE" | "ALL";

export default function Documents() {
  const documents = useQuery({ queryKey: ["documents"], queryFn: () => api.get<DocumentRow[]>("/documents") });
  const [open, setOpen] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [standing, setStanding] = useState<Standing>("IN_FORCE");
  const text = useQuery({
    queryKey: ["document", open],
    queryFn: () => api.get<{ text: string }>(`/documents/${open}`),
    enabled: open !== null,
  });

  const q = query.trim().toLowerCase();
  const rows = (documents.data ?? []).filter(
    (doc) =>
      (standing === "ALL" || doc.standing === "IN_FORCE") &&
      (!q || [doc.doc_id, doc.title, doc.issuer].some((field) => field.toLowerCase().includes(q))),
  );
  const current = documents.data?.find((doc) => doc.doc_id === open);

  return (
    <>
      <PageHeader
        title="Bank documents"
        subtitle="The manuals, circulars and notices that decide when money may be frozen. Every freeze names one of these. Read only."
      />
      <ErrorNote error={documents.error} />
      <div className="grid gap-6 lg:grid-cols-[24rem_1fr]">
        <Card padded={false} className="h-fit">
          <div className="space-y-2 border-b border-slate-100 p-4">
            <div className="relative">
              <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input className={`${inputClass} pl-9`} placeholder="Search id, title or issuer" value={query} onChange={(e) => setQuery(e.target.value)} />
            </div>
            <div className="flex items-center justify-between">
              <Segmented
                value={standing}
                onChange={setStanding}
                options={[
                  { id: "IN_FORCE", label: "In force" },
                  { id: "ALL", label: "All, with replaced" },
                ]}
              />
              <span className="text-xs text-slate-400">{rows.length}</span>
            </div>
          </div>
          {documents.isLoading ? (
            <LoadingRows rows={8} />
          ) : rows.length === 0 ? (
            <EmptyState title="No document matches" />
          ) : (
            <ul className="scroll-thin max-h-[65vh] divide-y divide-slate-100 overflow-y-auto">
              {rows.map((doc) => (
                <li key={doc.doc_id}>
                  <button
                    onClick={() => setOpen(doc.doc_id)}
                    className={`w-full px-4 py-3 text-left transition-colors ${
                      open === doc.doc_id ? "bg-amber-50 ring-1 ring-inset ring-amber-200" : "hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-slate-700">{doc.doc_id}</span>
                      {doc.standing !== "IN_FORCE" && <Pill value={doc.standing} />}
                      <span className="ml-auto text-[11px] text-slate-400">{doc.issuer}</span>
                    </div>
                    <div className="mt-0.5 line-clamp-2 text-sm text-slate-800">{doc.title}</div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card
          padded={false}
          title={current ? <span className="font-mono">{current.doc_id}</span> : "Choose a document"}
          subtitle={current ? current.title : undefined}
          right={current ? <Pill value={current.standing} /> : undefined}
        >
          {!open ? (
            <EmptyState title="Pick a document on the left" hint="Its full text opens here." icon={<BookIcon className="h-5 w-5" />} />
          ) : (
            <>
              {current && (
                <div className="flex flex-wrap gap-x-6 gap-y-1 border-b border-slate-100 px-5 py-3 text-xs text-slate-500">
                  <span>Issuer: <b className="font-medium text-slate-700">{current.issuer}</b></span>
                  <span>Effective: <b className="font-medium text-slate-700">{current.effective}</b></span>
                  {current.replaces && <span>Replaces: <b className="font-mono font-medium text-slate-700">{current.replaces}</b></span>}
                  <span>Format: {current.format}</span>
                </div>
              )}
              <div className="p-5">
                {text.isLoading ? (
                  <div className="space-y-2">
                    {[0, 1, 2, 3, 4, 5].map((i) => (
                      <Skeleton key={i} />
                    ))}
                  </div>
                ) : (
                  <pre className="scroll-thin max-h-[65vh] overflow-auto whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-800">
                    {text.data?.text}
                  </pre>
                )}
                <ErrorNote error={text.error} />
              </div>
            </>
          )}
        </Card>
      </div>
    </>
  );
}
