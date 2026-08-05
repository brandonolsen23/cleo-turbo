import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge, Heading, Text } from "@radix-ui/themes";
import { Buildings } from "@phosphor-icons/react";
import { fetchApi } from "../api/client";
import type { OrgSummary } from "../types";
import { formatCurrency } from "../lib/utils";

export default function OrganizationsPage() {
  const navigate = useNavigate();
  const [data, setData] = useState<{ results: OrgSummary[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchApi<{ results: OrgSummary[]; total: number }>("/organizations")
      .then(setData)
      .catch((e) => setError(String(e)));
  }, []);

  return (
    <div className="p-6">
      <div className="mb-1 flex items-center gap-2">
        <Buildings size={22} style={{ color: "var(--jade-9)" }} />
        <Heading size="6">Organizations</Heading>
      </div>
      <Text size="2" style={{ color: "var(--gray-9)" }}>
        Each organization is a group of entities (holding companies, trade
        names, c/o names) you've confirmed belong together. Numbers are
        computed live from those entities' transactions.
      </Text>

      {error && (
        <div className="mt-4 rounded-[var(--card-radius)] border border-[var(--gray-6)] p-5">
          <Text size="2" color="red">{error}</Text>
        </div>
      )}

      <div className="mt-5 rounded-[var(--card-radius)] border border-[var(--gray-6)] overflow-hidden">
        <table className="w-full text-[13px]">
          <thead className="bg-[var(--gray-2)]">
            <tr>
              {["Organization", "Status", "Entities", "JV", "Transactions", "Deal Volume", "Reviewed"].map((h) => (
                <th key={h} className="px-4 py-2 text-left text-[12px] font-medium" style={{ color: "var(--gray-9)" }}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data?.results.map((o) => (
              <tr
                key={o.org_id}
                className="cursor-pointer border-t border-[var(--gray-4)] hover:bg-[var(--gray-2)]"
                onClick={() => navigate(`/organizations/${o.org_slug}`)}
              >
                <td className="px-4 py-3">
                  <Text weight="medium">{o.display_name}</Text>
                  {o.known_flag ? (
                    <Badge color="amber" variant="soft" className="ml-2">known</Badge>
                  ) : null}
                </td>
                <td className="px-4 py-3">
                  <Badge color={o.status === "confirmed" ? "jade" : o.status === "proposed" ? "blue" : "gray"} variant="soft">
                    {o.status}
                  </Badge>
                </td>
                <td className="px-4 py-3">{o.member_count}</td>
                <td className="px-4 py-3">
                  {o.jv_member_count > 0 ? (
                    <Badge color="violet" variant="soft">{o.jv_member_count} JV</Badge>
                  ) : (
                    <span style={{ color: "var(--gray-8)" }}>—</span>
                  )}
                </td>
                <td className="px-4 py-3">{o.transaction_count.toLocaleString()}</td>
                <td className="px-4 py-3">{formatCurrency(o.gross_value)}</td>
                <td className="px-4 py-3" style={{ color: "var(--gray-9)" }}>
                  {o.confirmed_count} ✓ · {o.struck_count} ✕ ·{" "}
                  {o.member_count - o.confirmed_count - o.struck_count} open
                </td>
              </tr>
            ))}
            {data && data.results.length === 0 && (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center" style={{ color: "var(--gray-9)" }}>
                  No organizations loaded yet. Calibration files load via the admin reload endpoint.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
