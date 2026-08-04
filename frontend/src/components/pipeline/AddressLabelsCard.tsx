import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge, Button, Heading, Text } from "@radix-ui/themes";
import { ArrowsClockwise, Tag } from "@phosphor-icons/react";
import { fetchApi, postApi } from "../../api/client";

interface LabelSummary {
  generated_at: string | null;
  records_scanned: number;
  summary: Record<string, number>;
  record_counts: Record<string, number>;
}

interface LabelRow {
  source_id: string;
  display: string;
  group_role: string | null;
}

interface LabelRows {
  results: LabelRow[];
  total: number;
  page: number;
  pages: number;
}

const TYPE_META: Record<string, { label: string; color: "jade" | "amber" | "blue" | "gray" | "red" | "violet"; hint: string }> = {
  street_address:    { label: "Street address",    color: "jade",   hint: "geocodable" },
  legal_description: { label: "Legal description", color: "amber",  hint: "future: resolve parcels from legal text" },
  street_name_only:  { label: "Name line",         color: "blue",   hint: "centre/building names — feeds address groups" },
  lot_continuation:  { label: "Lot continuation",  color: "violet", hint: "attaches to preceding legal" },
  rural_route:       { label: "Rural route",       color: "gray",   hint: "" },
  unknown:           { label: "Unknown",           color: "red",    hint: "classifier could not type — review queue" },
};

export default function AddressLabelsCard() {
  const navigate = useNavigate();
  const [summary, setSummary] = useState<LabelSummary | null>(null);
  const [openType, setOpenType] = useState<string | null>(null);
  const [rows, setRows] = useState<LabelRows | null>(null);
  const [page, setPage] = useState(1);
  const [scanning, setScanning] = useState(false);

  const load = useCallback(() => {
    fetchApi<LabelSummary>("/address-labels").then(setSummary).catch(() => {});
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!openType) { setRows(null); return; }
    fetchApi<LabelRows>(`/address-labels/${openType}`, { page: String(page), per_page: "50" })
      .then(setRows).catch(() => {});
  }, [openType, page]);

  const rescan = () => {
    setScanning(true);
    postApi<LabelSummary>("/address-labels/scan", {})
      .then((s) => { setSummary(s); if (openType) setPage(1); })
      .finally(() => setScanning(false));
  };

  return (
    <div className="rounded-[var(--card-radius)] border border-[var(--gray-6)] p-5 flex flex-col gap-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <Tag size={18} style={{ color: "var(--accent-9)" }} />
          <Heading size="4" weight="medium">Address Labels</Heading>
        </div>
        <div className="flex items-center gap-3">
          {summary?.generated_at && (
            <Text size="1" style={{ color: "var(--gray-9)" }}>
              scanned {summary.generated_at} · {summary.records_scanned.toLocaleString()} records
            </Text>
          )}
          <Button size="1" variant="soft" disabled={scanning} onClick={rescan}>
            <ArrowsClockwise size={13} className={scanning ? "animate-spin" : ""} />
            {scanning ? "Scanning..." : "Rescan"}
          </Button>
        </div>
      </div>

      <Text size="1" style={{ color: "var(--gray-9)" }}>
        Every RT property address line, by classifier label (clean-data view — persists to the
        DB with the P3 schema work). Click a label to browse its lines.
      </Text>

      <div className="flex gap-2 flex-wrap">
        {Object.entries(TYPE_META).map(([t, meta]) => {
          const n = summary?.summary?.[t] ?? 0;
          const active = openType === t;
          return (
            <button key={t}
                    onClick={() => { setOpenType(active ? null : t); setPage(1); }}
                    className={`cursor-pointer rounded-md border px-3 py-2 text-left transition-colors ${
                      active ? "border-[var(--accent-8)] bg-[var(--accent-2)]" : "border-[var(--gray-5)] hover:bg-[var(--gray-2)]"
                    }`}
                    title={meta.hint}>
              <Badge size="1" variant="soft" color={meta.color}>{meta.label}</Badge>
              <Text size="3" weight="medium" className="block mt-1">{n.toLocaleString()}</Text>
              <Text size="1" style={{ color: "var(--gray-9)" }}>
                {(summary?.record_counts?.[t] ?? 0).toLocaleString()} records
              </Text>
            </button>
          );
        })}
      </div>

      {openType && rows && (
        <div className="flex flex-col gap-2">
          <div className="rounded-md border border-[var(--gray-5)] overflow-hidden">
            <table className="w-full text-[13px]">
              <thead>
                <tr style={{ background: "var(--gray-2)" }}>
                  <th className="text-left px-3 py-1.5 text-[12px] font-medium" style={{ color: "var(--gray-9)" }}>Line</th>
                  <th className="text-left px-3 py-1.5 text-[12px] font-medium w-28" style={{ color: "var(--gray-9)" }}>Role</th>
                  <th className="text-left px-3 py-1.5 text-[12px] font-medium w-28" style={{ color: "var(--gray-9)" }}>Record</th>
                </tr>
              </thead>
              <tbody>
                {rows.results.map((r, i) => (
                  <tr key={`${r.source_id}-${i}`} className="border-t border-[var(--gray-4)] hover:bg-[var(--gray-a2)]">
                    <td className="px-3 py-1.5">{r.display}</td>
                    <td className="px-3 py-1.5" style={{ color: "var(--gray-9)" }}>{r.group_role || "—"}</td>
                    <td className="px-3 py-1.5">
                      <span className="cursor-pointer" style={{ color: "var(--accent-11)" }}
                            onClick={() => navigate(`/transactions/${r.source_id}`)}>
                        {r.source_id}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.pages > 1 && (
            <div className="flex items-center justify-between">
              <Text size="1" style={{ color: "var(--gray-9)" }}>
                {rows.total.toLocaleString()} lines · page {rows.page} of {rows.pages}
              </Text>
              <div className="flex gap-2">
                <Button size="1" variant="soft" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
                <Button size="1" variant="soft" disabled={page >= rows.pages} onClick={() => setPage(page + 1)}>Next</Button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
