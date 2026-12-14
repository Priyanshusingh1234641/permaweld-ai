"use client";
import * as React from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MetricCard } from "@/components/dashboard/metric-card";
import { RecordList } from "@/components/shared/record-list";
import { LinkedRecordsPanel } from "@/components/shared/linked-records-panel";
import { AddAwardedTab } from "@/components/tender/add-awarded-tab";
import { useAwardedTenders } from "@/hooks/use-tender";
import { useAuthStore } from "@/stores/auth-store";
import { formatInr } from "@/lib/utils/format";
import { AWARDED_WRITE_ROLES } from "@/lib/domain/roles";
import type { ListColumn } from "@/lib/domain/record-list";
import type { AwardedRecord } from "@/types/tender";
import type { Role } from "@/types/auth";

// PART 5 — the Awarded list on the shared RecordList (search, filters,
// sort, pagination, Excel export), with the Quotation <-> Awarded <->
// Sales chain panel for whichever row is selected.
// Awarded-edit bug, 2026-12-14 (Mani). `onEdit` is passed only for a
// role that may actually write (see AwardedTab below), so the Edit
// button simply does not render for a read-only viewer. That is
// convenience, not the gate: Express (md + desk2) and then
// PortalStore.update()'s own require_write() both refuse the write
// regardless of what the browser shows.
function AwardedListTab({ onEdit }: { onEdit?: (row: AwardedRecord) => void }) {
  const { data, isLoading, isError, refetch } = useAwardedTenders();
  const [selected, setSelected] = React.useState("");

  const rows = data?.rows ?? [];
  const totalValue = rows.reduce((s, r) => s + (Number(r.awarded_value) || 0), 0);
  const productCount = rows.filter((r) => r.category === "Product").length;

  const columns: ListColumn<AwardedRecord>[] = React.useMemo(
    () => [
      { key: "offer_no", label: "Offer No", value: (a) => a.offer_no },
      { key: "po_date", label: "P.O. Date", value: (a) => a.po_date ?? "", isDate: true },
      { key: "client_name", label: "Client", value: (a) => a.client_name ?? "", filter: "client" },
      { key: "category", label: "Category", value: (a) => a.category ?? "Product", filter: "category" },
      { key: "state", label: "State", value: (a) => a.state || "-", filter: "state" },
      { key: "po_no", label: "P.O. No", value: (a) => a.po_no || "-" },
      { key: "awarded_value", label: "Awarded Value", value: (a) => Number(a.awarded_value) || 0, numeric: true },
      {
        key: "created_by",
        label: "Created By",
        // Older rows predate ownership being recorded, so they show "-"
        // rather than an invented name.
        value: (a) => String((a as unknown as { created_by?: string }).created_by ?? "-"),
      },
      ...(onEdit
        ? [
            {
              key: "edit",
              label: "",
              value: () => "",
              // Nothing to put in a spreadsheet; without this the export
              // gains a blank, unnamed column.
              exportable: false,
              render: (a: AwardedRecord) => (
                <button
                  type="button"
                  // The row itself toggles the linked-records panel, so an
                  // Edit click must not also do that.
                  onClick={(e) => {
                    e.stopPropagation();
                    onEdit(a);
                  }}
                  className="text-xs font-medium text-accent underline"
                  aria-label={`Edit awarded entry ${a.offer_no}`}
                >
                  Edit
                </button>
              ),
            } as ListColumn<AwardedRecord>,
          ]
        : []),
    ],
    [onEdit]
  );

  const selectedRow = rows.find((r) => r.offer_no === selected);

  return (
    <div>
      {rows.length > 0 && (
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <MetricCard label="Total Awarded" value={rows.length} tone="success" />
          <MetricCard label="Total Value" value={formatInr(totalValue)} />
          <MetricCard label="Products" value={productCount} tone="warning" />
        </div>
      )}

      <RecordList
        rows={rows}
        columns={columns}
        isLoading={isLoading}
        isError={isError}
        onRetry={() => refetch()}
        exportName="awarded"
        emptyMessage='No awarded orders yet. Add one from the "Add Awarded" tab.'
        rowKey={(a) => a.offer_no}
        onRowClick={(a) => setSelected(a.offer_no === selected ? "" : a.offer_no)}
        defaultSortKey="po_date"
      />

      {selectedRow && (
        <div className="mt-4 rounded-[var(--radius-control)] border border-border p-4">
          <LinkedRecordsPanel offerNo={selectedRow.offer_no} />
        </div>
      )}
      {!selectedRow && rows.length > 0 && (
        <p className="mt-2 text-xs text-muted-foreground">Click a row to see its quotation and invoices.</p>
      )}
    </div>
  );
}

export function AwardedTab() {
  const role = useAuthStore((s) => s.user?.role);
  // Awarded-edit bug, 2026-12-14 (Mani). Picking a row to edit switches
  // to the form tab with that record loaded; saving or cancelling comes
  // back to the list.
  const [tab, setTab] = React.useState("list");
  const [editing, setEditing] = React.useState<AwardedRecord | null>(null);

  const startEdit = React.useCallback((row: AwardedRecord) => {
    setEditing(row);
    setTab("add");
  }, []);

  const finishEdit = React.useCallback(() => {
    setEditing(null);
    setTab("list");
  }, []);

  // desk1 (Lijo) reads this list to pick an entry for an invoice but may
  // not add one, so they are not offered the tab at all. The backend
  // refuses the write regardless (tender.routes.ts + portal.permissions) —
  // hiding the tab is convenience, not the gate.
  const canAdd = AWARDED_WRITE_ROLES.includes(role as Role);

  if (!canAdd) {
    return (
      <div>
        <p className="mb-3 rounded-[var(--radius-control)] bg-surface-muted px-3 py-2 text-xs text-muted-foreground">
          You can view awarded orders here to raise an invoice against them. Only the Tender desk can add or change them.
        </p>
        <AwardedListTab />
      </div>
    );
  }

  return (
    <Tabs value={tab} onValueChange={(v) => { setTab(v); if (v === "list") setEditing(null); }}>
      <TabsList>
        <TabsTrigger value="list">Awarded List</TabsTrigger>
        <TabsTrigger value="add">{editing ? "Edit Awarded" : "Add Awarded"}</TabsTrigger>
      </TabsList>
      <TabsContent value="list">
        <AwardedListTab onEdit={startEdit} />
      </TabsContent>
      <TabsContent value="add">
        {/* `key` forces a fresh form when the edited record changes —
            without it the previous record's values would persist in
            component state. */}
        <AddAwardedTab
          key={editing?.offer_no ?? "new"}
          editing={editing ?? undefined}
          onDone={editing ? finishEdit : undefined}
        />
      </TabsContent>
    </Tabs>
  );
}
