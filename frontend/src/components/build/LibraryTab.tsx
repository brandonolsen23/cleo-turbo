import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Badge, Button, Heading, Text } from "@radix-ui/themes";
import { ArrowLeft, FileText } from "@phosphor-icons/react";
import { fetchApi } from "../../api/client";
import type { BrowseResponse, DocContent, DocMeta, Issue } from "../../types";

const STATUS_COLOR: Record<string, "jade" | "amber" | "gray"> = {
  ratified: "jade",
  draft: "amber",
  historical: "gray",
};

function fmtModified(ts: number): string {
  return new Date(ts * 1000).toLocaleDateString("en-US", {
    month: "short", day: "numeric", year: "numeric",
  });
}

export default function LibraryTab({
  openDoc, onOpenDoc, onCloseDoc,
}: {
  openDoc: string | null;
  onOpenDoc: (name: string) => void;
  onCloseDoc: () => void;
}) {
  const navigate = useNavigate();
  const [docs, setDocs] = useState<DocMeta[] | null>(null);
  const [doc, setDoc] = useState<DocContent | null>(null);
  const [tasks, setTasks] = useState<Issue[]>([]);

  useEffect(() => {
    fetchApi<{ results: DocMeta[] }>("/docs").then((r) => setDocs(r.results));
    fetchApi<BrowseResponse<Issue>>("/issues", { kind: "task", per_page: "200" })
      .then((r) => setTasks(r.results));
  }, []);

  const docName = openDoc ? openDoc.split("#")[0] : null;

  useEffect(() => {
    if (!docName) { setDoc(null); return; }
    setDoc(null);
    fetchApi<DocContent>(`/docs/${docName}`).then(setDoc).catch(() => setDoc(null));
  }, [docName]);

  const citingTasks = useMemo(
    () => (docName ? tasks.filter((t) => t.doc_ref && t.doc_ref.split("#")[0] === docName) : []),
    [tasks, docName],
  );

  if (docName) {
    return (
      <div className="flex flex-col gap-4">
        <div className="flex items-center justify-between">
          <Button size="1" variant="ghost" onClick={onCloseDoc}>
            <ArrowLeft size={13} /> Library
          </Button>
          {doc && (
            <div className="flex items-center gap-2">
              {doc.status && (
                <Badge size="1" variant="soft" color={STATUS_COLOR[doc.status] || "gray"}>
                  {doc.status}
                </Badge>
              )}
              <Text size="1" style={{ color: "var(--gray-9)" }}>
                Updated {fmtModified(doc.modified_at)}
              </Text>
            </div>
          )}
        </div>

        {citingTasks.length > 0 && (
          <div className="rounded-[var(--card-radius)] border border-[var(--gray-6)] px-4 py-3">
            <Text size="1" weight="medium" style={{ color: "var(--gray-9)" }}>
              {citingTasks.length} task{citingTasks.length === 1 ? "" : "s"} cite this doc
            </Text>
            <div className="flex flex-col gap-1 mt-2">
              {citingTasks.map((t) => (
                <div key={t.id} className="flex items-center gap-2 text-[13px]">
                  <Badge size="1" variant="soft"
                         color={t.status === "resolved" ? "jade" : t.status === "in_progress" ? "blue" : "amber"}>
                    {t.status.replace("_", " ")}
                  </Badge>
                  <span className="cursor-pointer truncate" style={{ color: "var(--accent-11)" }}
                        onClick={() => navigate(`/issues/${t.id}`)}>
                    {t.title}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="rounded-[var(--card-radius)] border border-[var(--gray-6)] px-6 py-5
                        [&_h1]:text-[22px] [&_h1]:font-semibold [&_h1]:mt-2 [&_h1]:mb-3
                        [&_h2]:text-[17px] [&_h2]:font-semibold [&_h2]:mt-6 [&_h2]:mb-2
                        [&_h3]:text-[15px] [&_h3]:font-semibold [&_h3]:mt-4 [&_h3]:mb-1.5
                        [&_p]:text-[14px] [&_p]:leading-relaxed [&_p]:my-2
                        [&_li]:text-[14px] [&_li]:leading-relaxed [&_li]:my-0.5
                        [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5
                        [&_code]:text-[12.5px] [&_code]:px-1 [&_code]:py-0.5 [&_code]:rounded [&_code]:bg-[var(--gray-3)]
                        [&_pre]:bg-[var(--gray-2)] [&_pre]:p-3 [&_pre]:rounded-md [&_pre]:overflow-x-auto [&_pre_code]:bg-transparent
                        [&_table]:w-full [&_table]:text-[13px] [&_table]:border-collapse [&_table]:my-3
                        [&_th]:text-left [&_th]:px-2 [&_th]:py-1.5 [&_th]:bg-[var(--gray-2)] [&_th]:border [&_th]:border-[var(--gray-5)] [&_th]:text-[12px]
                        [&_td]:px-2 [&_td]:py-1.5 [&_td]:border [&_td]:border-[var(--gray-5)] [&_td]:align-top
                        [&_blockquote]:border-l-2 [&_blockquote]:border-[var(--gray-6)] [&_blockquote]:pl-3
                        [&_hr]:my-5 [&_hr]:border-[var(--gray-5)]"
             style={{ color: "var(--gray-12)" }}>
          {doc
            ? <ReactMarkdown remarkPlugins={[remarkGfm]}>{doc.content}</ReactMarkdown>
            : <Text size="2" style={{ color: "var(--gray-9)" }}>Loading...</Text>}
        </div>
      </div>
    );
  }

  const primary = (docs || []).filter((d) => !d.is_scratch);
  const scratch = (docs || []).filter((d) => d.is_scratch);
  const taskCount = (name: string) =>
    tasks.filter((t) => t.doc_ref && t.doc_ref.split("#")[0] === name).length;

  const DocRow = ({ d }: { d: DocMeta }) => (
    <div onClick={() => onOpenDoc(d.name)}
         className="flex items-center gap-3 px-4 py-2.5 border-t border-[var(--gray-4)] cursor-pointer hover:bg-[var(--gray-a2)] first:border-t-0">
      <FileText size={16} style={{ color: d.is_scratch ? "var(--gray-8)" : "var(--accent-9)" }} />
      <div className="flex-1 min-w-0">
        <Text size="2" weight="medium" className="block truncate"
              style={{ color: d.is_scratch ? "var(--gray-10)" : "var(--gray-12)" }}>
          {d.title}
        </Text>
        <Text size="1" style={{ color: "var(--gray-9)" }}>
          {d.name} · updated {fmtModified(d.modified_at)}
        </Text>
      </div>
      {taskCount(d.name) > 0 && (
        <Badge size="1" variant="soft" color="blue">{taskCount(d.name)} tasks</Badge>
      )}
      {d.status && (
        <Badge size="1" variant="soft" color={STATUS_COLOR[d.status] || "gray"}>{d.status}</Badge>
      )}
    </div>
  );

  return (
    <div className="flex flex-col gap-4">
      {!docs && <Text size="2" style={{ color: "var(--gray-9)" }}>Loading...</Text>}
      {docs && (
        <>
          <div className="rounded-[var(--card-radius)] border border-[var(--gray-6)] overflow-hidden">
            {primary.map((d) => <DocRow key={d.name} d={d} />)}
            {primary.length === 0 && (
              <div className="px-4 py-8 text-center">
                <Text size="2" style={{ color: "var(--gray-9)" }}>No docs found.</Text>
              </div>
            )}
          </div>
          {scratch.length > 0 && (
            <>
              <Heading size="2" weight="medium" style={{ color: "var(--gray-9)" }}>
                Working scratch
              </Heading>
              <div className="rounded-[var(--card-radius)] border border-[var(--gray-6)] overflow-hidden">
                {scratch.map((d) => <DocRow key={d.name} d={d} />)}
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
