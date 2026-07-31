import { useCallback, useEffect, useState } from "react";
import { Badge, Button, Text } from "@radix-ui/themes";
import { ArrowSquareOut, ArrowsClockwise } from "@phosphor-icons/react";
import { fetchApi, postApi } from "../../api/client";
import { formatDate } from "../../lib/utils";

interface RecaptureRow {
  file: string;
  pin: string | null;
  version: string | null;
  expanded: number | null;
  truncated_notes: boolean;
  dialog_corrupted: boolean;
  mtime: number;
}

interface RecaptureAudit {
  summary: {
    scanned_files: number;
    distinct_pins: number;
    queue_size: number;
    truncated: number;
    dialog_corrupted: number;
    unattributed_files: number;
  } | null;
  generated_at: string | null;
  queue: RecaptureRow[];
}

export default function RecaptureTab() {
  const [data, setData] = useState<RecaptureAudit | null>(null);
  const [scanning, setScanning] = useState(false);

  const load = useCallback(() => {
    fetchApi<RecaptureAudit>("/gw-recapture").then(setData);
  }, []);

  useEffect(() => { load(); }, [load]);

  const rescan = () => {
    setScanning(true);
    postApi<RecaptureAudit>("/gw-recapture/scan", {})
      .then(setData)
      .finally(() => setScanning(false));
  };

  if (!data) return <Text size="2" style={{ color: "var(--gray-9)" }}>Loading...</Text>;

  const s = data.summary;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <Text size="2" style={{ color: "var(--gray-11)" }}>
          {s
            ? `${s.queue_size} PINs need recapture (${s.truncated} truncated package notes, ${s.dialog_corrupted} dialog-corrupted) · ${s.distinct_pins.toLocaleString()} PINs across ${s.scanned_files.toLocaleString()} captures`
            : "No audit run yet."}
          {data.generated_at && (
            <span style={{ color: "var(--gray-9)" }}> · scanned {data.generated_at}</span>
          )}
        </Text>
        <Button size="1" variant="soft" disabled={scanning} onClick={rescan}>
          <ArrowsClockwise size={13} className={scanning ? "animate-spin" : ""} />
          {scanning ? "Scanning..." : "Rescan"}
        </Button>
      </div>

      <Text size="1" style={{ color: "var(--gray-9)" }}>
        Open a PIN in GeoWarehouse (extension v1.3.0+ captures it clean on view), let the
        watcher ingest it, then Rescan — recaptured PINs drop off automatically.
      </Text>

      <div className="rounded-[var(--card-radius)] border border-[var(--gray-6)] overflow-hidden">
        <table className="w-full text-[13px]">
          <thead>
            <tr style={{ background: "var(--gray-2)" }}>
              <th className="text-left px-3 py-2 text-[12px] font-medium" style={{ color: "var(--gray-9)" }}>PIN</th>
              <th className="text-left px-3 py-2 text-[12px] font-medium" style={{ color: "var(--gray-9)" }}>Problem</th>
              <th className="text-left px-3 py-2 text-[12px] font-medium" style={{ color: "var(--gray-9)" }}>Captured by</th>
              <th className="text-left px-3 py-2 text-[12px] font-medium" style={{ color: "var(--gray-9)" }}>Latest capture</th>
            </tr>
          </thead>
          <tbody>
            {data.queue.map((r) => (
              <tr key={r.file} className="border-t border-[var(--gray-4)] hover:bg-[var(--gray-a2)]">
                <td className="px-3 py-2">
                  {r.pin ? (
                    <a
                      href={`https://collaboration.geowarehouse.ca/ui/home?pin=${r.pin}`}
                      target="_blank" rel="noopener noreferrer"
                      className="no-underline inline-flex items-center gap-1 font-medium"
                      style={{ color: "var(--accent-11)" }}
                    >
                      {r.pin} <ArrowSquareOut size={12} />
                    </a>
                  ) : (
                    <span style={{ color: "var(--gray-9)" }} title={r.file}>unattributed</span>
                  )}
                </td>
                <td className="px-3 py-2">
                  <div className="flex gap-1">
                    {r.truncated_notes && (
                      <Badge size="1" variant="soft" color="amber">truncated notes</Badge>
                    )}
                    {r.dialog_corrupted && (
                      <Badge size="1" variant="soft" color="red">dialog corrupted</Badge>
                    )}
                  </div>
                </td>
                <td className="px-3 py-2" style={{ color: "var(--gray-11)" }}>
                  {r.version ? `v${r.version}` : "pre-stamp"}
                </td>
                <td className="px-3 py-2" style={{ color: "var(--gray-11)" }}>
                  {formatDate(new Date(r.mtime * 1000).toISOString().slice(0, 10))}
                </td>
              </tr>
            ))}
            {data.queue.length === 0 && (
              <tr>
                <td colSpan={4} className="px-3 py-10 text-center" style={{ color: "var(--gray-9)" }}>
                  Queue is clear.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
