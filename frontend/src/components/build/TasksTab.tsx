import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge, Button, Heading, Text } from "@radix-ui/themes";
import { CheckCircle, Circle, CircleHalf, FileText, Plus } from "@phosphor-icons/react";
import { fetchApi, mutateApi, postApi } from "../../api/client";
import type { BrowseResponse, BuildPhase, Issue, IssueStatus } from "../../types";

const PHASE_ORDER: BuildPhase[] = ["P0", "P1", "P2", "P3", "P4", "P5", "rulebook", "stray"];

const PHASE_LABELS: Record<BuildPhase, string> = {
  P0: "Phase 0 — Ratify contracts",
  P1: "Phase 1 — Capture & GW parser",
  P2: "Phase 2 — RT parser fixes",
  P3: "Phase 3 — Additive stores",
  P4: "Phase 4 — Determinations",
  P5: "Phase 5 — Display repoint",
  rulebook: "Display rulebook fixes",
  stray: "Strays & quick wins",
};

const NEXT_STATUS: Record<string, IssueStatus> = {
  open: "in_progress",
  in_progress: "resolved",
  resolved: "open",
};

function StatusIcon({ status }: { status: IssueStatus }) {
  if (status === "resolved")
    return <CheckCircle size={18} weight="fill" style={{ color: "var(--jade-9)" }} />;
  if (status === "in_progress")
    return <CircleHalf size={18} weight="fill" style={{ color: "var(--blue-9)" }} />;
  return <Circle size={18} style={{ color: "var(--gray-8)" }} />;
}

export default function TasksTab({ onOpenDoc }: { onOpenDoc: (docRef: string) => void }) {
  const navigate = useNavigate();
  const [tasks, setTasks] = useState<Issue[] | null>(null);
  const [adding, setAdding] = useState<BuildPhase | null>(null);
  const [newTitle, setNewTitle] = useState("");
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => {
    fetchApi<BrowseResponse<Issue>>("/issues", {
      kind: "task", per_page: "200", sort: "id", order: "asc",
    }).then((res) => setTasks(res.results));
  }, []);

  useEffect(() => { load(); }, [load]);

  const byId = useMemo(() => {
    const m = new Map<number, Issue>();
    (tasks || []).forEach((t) => m.set(t.id, t));
    return m;
  }, [tasks]);

  const grouped = useMemo(() => {
    const g = new Map<BuildPhase, Issue[]>();
    PHASE_ORDER.forEach((p) => g.set(p, []));
    (tasks || []).forEach((t) => {
      const p: BuildPhase = (t.phase as BuildPhase) || "stray";
      if (!g.has(p)) g.set(p, []);
      g.get(p)!.push(t);
    });
    return g;
  }, [tasks]);

  const cycleStatus = (t: Issue) => {
    const next = NEXT_STATUS[t.status] || "open";
    setTasks((prev) =>
      prev ? prev.map((x) => (x.id === t.id ? { ...x, status: next } : x)) : prev);
    mutateApi<Issue>(`/issues/${t.id}`, "PATCH", { status: next }).catch(() => load());
  };

  const addTask = (phase: BuildPhase) => {
    const title = newTitle.trim();
    if (!title || saving) return;
    setSaving(true);
    postApi<Issue>("/issues", {
      entity_type: "general",
      categories: ["other"],
      title,
      description: `Added from the Build page (${PHASE_LABELS[phase]}).`,
      kind: "task",
      phase,
    }).then(() => {
      setNewTitle("");
      setAdding(null);
      load();
    }).finally(() => setSaving(false));
  };

  if (!tasks) return <Text size="2" style={{ color: "var(--gray-9)" }}>Loading...</Text>;

  return (
    <div className="flex flex-col gap-5">
      {PHASE_ORDER.map((phase) => {
        const items = grouped.get(phase) || [];
        if (items.length === 0 && adding !== phase) {
          return (
            <div key={phase} className="flex items-center justify-between">
              <Heading size="3" weight="medium" style={{ color: "var(--gray-9)" }}>
                {PHASE_LABELS[phase]}
              </Heading>
              <Button size="1" variant="ghost" onClick={() => setAdding(phase)}>
                <Plus size={13} /> Add
              </Button>
            </div>
          );
        }
        const done = items.filter((t) => t.status === "resolved").length;
        return (
          <div key={phase} className="rounded-[var(--card-radius)] border border-[var(--gray-6)] overflow-hidden">
            <div className="flex items-center justify-between px-4 py-2.5" style={{ background: "var(--gray-2)" }}>
              <Heading size="3" weight="medium">{PHASE_LABELS[phase]}</Heading>
              <div className="flex items-center gap-3">
                <Text size="1" style={{ color: "var(--gray-9)" }}>{done}/{items.length} done</Text>
                <Button size="1" variant="ghost" onClick={() => { setAdding(phase); setNewTitle(""); }}>
                  <Plus size={13} /> Add
                </Button>
              </div>
            </div>
            <div>
              {items.map((t) => {
                const blocker = t.blocked_by ? byId.get(t.blocked_by) : null;
                const blocked = blocker && blocker.status !== "resolved";
                return (
                  <div key={t.id}
                       className="flex items-center gap-3 px-4 py-2 border-t border-[var(--gray-4)] hover:bg-[var(--gray-a2)]">
                    <button onClick={() => cycleStatus(t)} title="Cycle status"
                            className="shrink-0 cursor-pointer bg-transparent border-0 p-0 flex">
                      <StatusIcon status={t.status} />
                    </button>
                    <span
                      onClick={() => navigate(`/issues/${t.id}`)}
                      className="cursor-pointer text-[13px] flex-1 min-w-0 truncate"
                      style={{
                        color: t.status === "resolved" ? "var(--gray-9)" : "var(--gray-12)",
                        textDecoration: t.status === "resolved" ? "line-through" : "none",
                      }}>
                      {t.title}
                    </span>
                    {blocked && (
                      <Badge size="1" variant="soft" color="amber" title={blocker!.title}>
                        blocked by #{t.blocked_by}
                      </Badge>
                    )}
                    {t.status === "resolved" && t.fixed_in_commit && (
                      <Badge size="1" variant="soft" color="jade"
                             title={`Fixed in commit ${t.fixed_in_commit}`}>
                        <code style={{ fontSize: 11 }}>{t.fixed_in_commit}</code>
                      </Badge>
                    )}
                    {t.doc_ref && (
                      <button onClick={() => onOpenDoc(t.doc_ref!)}
                              className="shrink-0 cursor-pointer bg-transparent border-0 p-0 flex items-center gap-1 text-[12px]"
                              style={{ color: "var(--accent-11)" }} title={t.doc_ref}>
                        <FileText size={13} />
                        {t.doc_ref.split("#")[0].replace(/\.md$/, "")}
                      </button>
                    )}
                  </div>
                );
              })}
              {adding === phase && (
                <div className="flex items-center gap-2 px-4 py-2 border-t border-[var(--gray-4)]">
                  <input
                    autoFocus
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") addTask(phase);
                      if (e.key === "Escape") setAdding(null);
                    }}
                    placeholder="Task title..."
                    className="flex-1 h-7 px-2 text-[13px] rounded border border-[var(--gray-6)] bg-white outline-none focus:border-[var(--accent-7)]"
                    style={{ color: "var(--gray-12)" }}
                  />
                  <Button size="1" variant="soft" disabled={saving || !newTitle.trim()} onClick={() => addTask(phase)}>
                    Add
                  </Button>
                  <Button size="1" variant="ghost" onClick={() => setAdding(null)}>Cancel</Button>
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
