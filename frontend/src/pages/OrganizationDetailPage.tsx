import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge, Button, Heading, Tabs, Text } from "@radix-ui/themes";
import { Check, X } from "@phosphor-icons/react";
import { fetchApi, postApi } from "../api/client";
import type { OrgDetail, OrgMembership } from "../types";
import { formatCurrency, formatDate } from "../lib/utils";

function VerdictBadge({ m }: { m: OrgMembership }) {
  if (m.verdict === "confirmed") return <Badge color="jade" variant="soft">confirmed</Badge>;
  if (m.verdict === "struck") return <Badge color="red" variant="soft">detached</Badge>;
  return <Badge color="blue" variant="soft">to review</Badge>;
}

function MemberRow({ m, onVerdict }: { m: OrgMembership; onVerdict: (m: OrgMembership, v: "confirmed" | "struck" | null) => void }) {
  const [open, setOpen] = useState(false);
  const struck = m.verdict === "struck";
  return (
    <div className={`border-t border-[var(--gray-4)] ${struck ? "opacity-60" : ""}`}>
      <div
        className="flex cursor-pointer items-center gap-3 px-4 py-2.5 hover:bg-[var(--gray-2)]"
        onClick={() => setOpen(!open)}
      >
        <div className="min-w-0 flex-1">
          <Text size="2" weight="medium" className={struck ? "line-through" : ""}>
            {m.entity_name}
          </Text>
          <span className="ml-2 inline-flex gap-1 align-middle">
            {m.membership_kind === "jv" && (
              <Badge color="violet" variant="soft">JV{m.jv_partner ? ` · ${m.jv_partner}` : ""}</Badge>
            )}
            {m.class === "name_fragment" && <Badge color="gray" variant="soft">fragment</Badge>}
            {!m.registry_linked && <Badge color="red" variant="outline">no registry link</Badge>}
          </span>
        </div>
        <Text size="1" style={{ color: "var(--gray-9)" }}>
          {m.n_appearances ?? 0} appearances
          {m.first_seen ? ` · ${m.first_seen.slice(0, 4)}–${(m.last_seen || "").slice(0, 4)}` : ""}
        </Text>
        <VerdictBadge m={m} />
        <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
          {m.verdict !== "confirmed" && (
            <Button size="1" variant="soft" color="jade" onClick={() => onVerdict(m, "confirmed")}>
              <Check size={13} /> Confirm
            </Button>
          )}
          {m.verdict !== "struck" && (
            <Button size="1" variant="soft" color="red" onClick={() => onVerdict(m, "struck")}>
              <X size={13} /> Detach
            </Button>
          )}
          {m.verdict && (
            <Button size="1" variant="ghost" onClick={() => onVerdict(m, null)}>
              Reset
            </Button>
          )}
        </div>
      </div>
      {open && (
        <div className="bg-[var(--gray-2)] px-6 py-3">
          {m.explanation && (
            <Text as="p" size="2" className="mb-2">{m.explanation}</Text>
          )}
          {m.struck_reason && (
            <Text as="p" size="2" color="red" className="mb-2">Detached: {m.struck_reason}</Text>
          )}
          <table className="w-full text-[12px]">
            <tbody>
              {m.evidence.map((ev, i) => (
                <tr key={i} className="border-t border-[var(--gray-4)]">
                  <td className="py-1 pr-3 font-mono">{ev.source_id}</td>
                  <td className="py-1 pr-3"><Badge variant="outline" color="gray">{ev.kind}</Badge></td>
                  <td className="py-1 pr-3">{ev.value}</td>
                  <td className="py-1" style={{ color: "var(--gray-9)" }}>
                    {ev.corpus_count != null ? `corpus: ${ev.corpus_count}` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {m.ruled_by && (
            <Text size="1" style={{ color: "var(--gray-9)" }}>
              Ruled by {m.ruled_by} · {m.ruled_at ? formatDate(m.ruled_at) : ""}
            </Text>
          )}
        </div>
      )}
    </div>
  );
}

export default function OrganizationDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [org, setOrg] = useState<OrgDetail | null>(null);

  const load = useCallback(() => {
    fetchApi<OrgDetail>(`/organizations/${id}`).then(setOrg);
  }, [id]);
  useEffect(load, [load]);

  const onVerdict = async (m: OrgMembership, verdict: "confirmed" | "struck" | null) => {
    let reason: string | undefined;
    if (verdict === "struck") {
      reason = window.prompt(`Detach "${m.entity_name}" — why doesn't it belong? (kept on record so it never gets re-suggested)`) || undefined;
      if (reason === undefined) return; // cancelled
    }
    await postApi(`/organizations/${org!.org_id}/memberships/${m.id}/verdict`, { verdict, reason });
    load();
  };

  if (!org) return <div className="p-6"><Text style={{ color: "var(--gray-9)" }}>Loading…</Text></div>;

  const openCount = org.member_count - org.confirmed_count - org.struck_count;

  return (
    <div className="p-6">
      <Link to="/organizations" className="text-[13px] no-underline" style={{ color: "var(--accent-11)" }}>
        ← Organizations
      </Link>
      <div className="mt-2 flex items-center gap-3">
        <Heading size="6">{org.display_name}</Heading>
        <Badge color={org.status === "confirmed" ? "jade" : "blue"} variant="soft">{org.status}</Badge>
        {org.known_flag ? <Badge color="amber" variant="soft">known</Badge> : null}
      </div>
      {org.seed && (
        <Text size="2" style={{ color: "var(--gray-9)" }}>Seed: {org.seed}</Text>
      )}

      <div className="mt-4 grid grid-cols-5 gap-4">
        {[
          ["Portfolio", `${org.portfolio.count}`, `properties held · ${Object.entries(org.portfolio.asset_mix).map(([k, v]) => `${v} ${k}`).join(" · ") || "—"}`],
          ["Portfolio Value", formatCurrency(org.portfolio.acquisition_value), "at acquisition (GW/current value later)"],
          ["Buys", `${org.activity.buyers?.count ?? 0}`, formatCurrency(org.activity.buyers?.volume ?? 0) + " total buy volume"],
          ["Sells", `${org.activity.sellers?.count ?? 0}`, formatCurrency(org.activity.sellers?.volume ?? 0) + " total sell volume"],
          ["Transactions", org.transaction_count.toLocaleString(), `${formatCurrency(org.gross_value)} all-time deal volume`],
        ].map(([label, value, sub]) => (
          <div key={label} className="rounded-[var(--card-radius)] border border-[var(--gray-6)] p-5">
            <Text size="1" style={{ color: "var(--gray-9)" }}>{label}</Text>
            <Heading size="5" className="mt-1">{value}</Heading>
            <Text size="1" style={{ color: "var(--gray-9)" }}>{sub}</Text>
          </div>
        ))}
      </div>

      <Tabs.Root defaultValue="portfolio" className="mt-5">
        <Tabs.List>
          <Tabs.Trigger value="portfolio">Portfolio ({org.portfolio.count})</Tabs.Trigger>
          <Tabs.Trigger value="transactions">Transactions ({org.transaction_count})</Tabs.Trigger>
          <Tabs.Trigger value="members">
            Entities ({org.member_count}){openCount > 0 ? ` · ${openCount} to review` : ""}
          </Tabs.Trigger>
          <Tabs.Trigger value="spine">Spine & Inputs</Tabs.Trigger>
          <Tabs.Trigger value="flags">Flags ({org.flags?.length ?? 0}) & Exclusions ({org.exclusions?.length ?? 0})</Tabs.Trigger>
        </Tabs.List>

        <Tabs.Content value="portfolio">
          <div className="mt-4 rounded-[var(--card-radius)] border border-[var(--gray-6)] overflow-hidden">
            <table className="w-full text-[13px]">
              <thead className="bg-[var(--gray-2)]">
                <tr>
                  {["Property", "City", "Asset Class", "Size", "Acquired", "Price Paid", "Held Via"].map((h) => (
                    <th key={h} className="px-4 py-2 text-left text-[12px] font-medium" style={{ color: "var(--gray-9)" }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {org.portfolio.properties.map((h) => (
                  <tr
                    key={h.property_id}
                    className="cursor-pointer border-t border-[var(--gray-4)] hover:bg-[var(--gray-2)]"
                    onClick={() => navigate(`/properties/${h.property_id}`)}
                  >
                    <td className="px-4 py-2">{h.display_address || "—"}</td>
                    <td className="px-4 py-2">{h.city || "—"}</td>
                    <td className="px-4 py-2">
                      {h.asset_class ? <Badge variant="soft" color="gray">{h.asset_class}</Badge> : "—"}
                    </td>
                    <td className="px-4 py-2">
                      {h.building_size_value
                        ? `${h.building_size_value.toLocaleString()} ${h.building_size_unit || ""}`
                        : "—"}
                    </td>
                    <td className="px-4 py-2">{h.acquired_date ? formatDate(h.acquired_date) : "—"}</td>
                    <td className="px-4 py-2">{h.acquired_price ? formatCurrency(h.acquired_price) : "—"}</td>
                    <td className="px-4 py-2" style={{ color: "var(--gray-11)" }}>{h.held_via}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Tabs.Content>

        <Tabs.Content value="members">
          <div className="mt-4 rounded-[var(--card-radius)] border border-[var(--gray-6)] overflow-hidden">
            {org.members.map((m) => (
              <MemberRow key={m.id} m={m} onVerdict={onVerdict} />
            ))}
          </div>
        </Tabs.Content>

        <Tabs.Content value="transactions">
          <div className="mt-4 rounded-[var(--card-radius)] border border-[var(--gray-6)] overflow-hidden">
            <table className="w-full text-[13px]">
              <thead className="bg-[var(--gray-2)]">
                <tr>
                  {["RT ID", "Date", "Price", "Property", "City", "Entities On Deal", "Side"].map((h) => (
                    <th key={h} className="px-4 py-2 text-left text-[12px] font-medium" style={{ color: "var(--gray-9)" }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {org.transactions.map((t) => (
                  <tr
                    key={t.source_id}
                    className="cursor-pointer border-t border-[var(--gray-4)] hover:bg-[var(--gray-2)]"
                    onClick={() => t.property_id && navigate(`/properties/${t.property_id}`)}
                  >
                    <td className="px-4 py-2 font-mono text-[12px]">{t.source_id}</td>
                    <td className="px-4 py-2">{t.sale_date ? formatDate(t.sale_date) : "—"}</td>
                    <td className="px-4 py-2">{t.sale_price ? formatCurrency(t.sale_price) : "—"}</td>
                    <td className="px-4 py-2">{t.display_address || "—"}</td>
                    <td className="px-4 py-2">{t.city || "—"}</td>
                    <td className="px-4 py-2" style={{ color: "var(--gray-11)" }}>{t.via_entities.split(",").join(", ")}</td>
                    <td className="px-4 py-2">
                      <Badge variant="soft" color={t.side === "buyer" ? "jade" : "orange"}>
                        {t.side === "buyer" ? "bought" : "sold"}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Tabs.Content>

        <Tabs.Content value="spine">
          <div className="mt-4 grid grid-cols-2 gap-4">
            <div className="rounded-[var(--card-radius)] border border-[var(--gray-6)] p-5">
              <Heading size="3" className="mb-2">Spine</Heading>
              {org.spine && (
                <>
                  <Text size="1" weight="medium" style={{ color: "var(--gray-9)" }}>ADDRESSES</Text>
                  {org.spine.addresses.map((a) => <Text key={a} as="p" size="2">{a}</Text>)}
                  <Text size="1" weight="medium" style={{ color: "var(--gray-9)" }} className="mt-3 block">CONTACTS</Text>
                  <Text as="p" size="2">{org.spine.contacts.join(" · ")}</Text>
                  <Text size="1" weight="medium" style={{ color: "var(--gray-9)" }} className="mt-3 block">PHONES</Text>
                  <Text as="p" size="2">{org.spine.phones.join(" · ")}</Text>
                  <Text size="1" weight="medium" style={{ color: "var(--gray-9)" }} className="mt-3 block">DISCRIMINATIVENESS</Text>
                  {Object.entries(org.spine.discriminativeness).filter(([k]) => k !== "_note").map(([k, v]) => (
                    <Text key={k} as="p" size="1">{k}: <b>{String(v)}</b></Text>
                  ))}
                  {org.spine.discriminativeness._note && (
                    <Text as="p" size="1" className="mt-2" style={{ color: "var(--gray-9)" }}>
                      {String(org.spine.discriminativeness._note)}
                    </Text>
                  )}
                </>
              )}
            </div>
            <div className="rounded-[var(--card-radius)] border border-[var(--gray-6)] p-5">
              <Heading size="3" className="mb-2">Inputs Consulted</Heading>
              <Text size="1" style={{ color: "var(--gray-9)" }} as="p" className="mb-2">
                Every field the run read — zero-hit and deliberately-unconsulted fields included.
              </Text>
              <table className="w-full text-[12px]">
                <tbody>
                  {org.inputs && Object.entries(org.inputs).filter(([k]) => k !== "_meaning").map(([field, v]) => (
                    <tr key={field} className="border-t border-[var(--gray-4)]">
                      <td className="py-1 pr-2 font-mono">{field}</td>
                      <td className="py-1 pr-2 text-right">{(v.hits ?? v.dh_hits) ?? "—"}</td>
                      <td className="py-1" style={{ color: "var(--gray-9)" }}>{v.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </Tabs.Content>

        <Tabs.Content value="flags">
          <div className="mt-4 grid grid-cols-2 gap-4">
            <div className="rounded-[var(--card-radius)] border border-[var(--gray-6)] p-5">
              <Heading size="3" className="mb-2">Flags</Heading>
              {(org.flags || []).map((f, i) => (
                <div key={i} className="mb-3 border-t border-[var(--gray-4)] pt-2 first:border-t-0">
                  <Text as="p" size="2" weight="medium">{f.candidate}</Text>
                  <Text as="p" size="2">{f.question}</Text>
                  <Text as="p" size="1" style={{ color: "var(--gray-9)" }}>Would decide: {f.would_decide}</Text>
                  {f.resolution && <Text as="p" size="1" color="jade">{f.resolution}</Text>}
                </div>
              ))}
            </div>
            <div className="rounded-[var(--card-radius)] border border-[var(--gray-6)] p-5">
              <Heading size="3" className="mb-2">Exclusions (recorded near-misses)</Heading>
              {(org.exclusions || []).map((e, i) => (
                <div key={i} className="mb-3 border-t border-[var(--gray-4)] pt-2 first:border-t-0">
                  <Text as="p" size="2" weight="medium">{e.candidate}</Text>
                  <Text as="p" size="1" style={{ color: "var(--gray-9)" }}>{e.reason}</Text>
                </div>
              ))}
            </div>
          </div>
        </Tabs.Content>
      </Tabs.Root>
    </div>
  );
}
