import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import type { DocumentRow } from "../api/types";
import { Card, ErrorNote, Pill } from "../components/ui";

export default function Documents() {
  const documents = useQuery({ queryKey: ["documents"], queryFn: () => api.get<DocumentRow[]>("/documents") });
  const [open, setOpen] = useState<string | null>(null);
  const text = useQuery({
    queryKey: ["document", open],
    queryFn: () => api.get<{ text: string }>(`/documents/${open}`),
    enabled: open !== null,
  });

  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card title="Bank documents (read only)">
        <ErrorNote error={documents.error} />
        <ul className="max-h-[70vh] space-y-1 overflow-auto text-sm">
          {(documents.data ?? []).map((doc) => (
            <li key={doc.doc_id}>
              <button className="w-full rounded px-2 py-1 text-left hover:bg-slate-100" onClick={() => setOpen(doc.doc_id)}>
                <span className="font-mono text-xs">{doc.doc_id}</span> {doc.title}{" "}
                {doc.standing !== "IN_FORCE" && <Pill value={doc.standing} />}
              </button>
            </li>
          ))}
        </ul>
      </Card>
      <Card title={open ?? "Choose a document"}>
        <pre className="max-h-[70vh] overflow-auto whitespace-pre-wrap text-sm">{text.data?.text}</pre>
      </Card>
    </div>
  );
}
