export function DataTable({
  columns,
  rows,
  keyField = "id",
  onRowClick,
  emptyState,
}) {
  if (!rows || rows.length === 0) {
    return emptyState || null;
  }

  return (
    <div className="overflow-hidden rounded-xl border border-forensic-border bg-forensic-card">
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-forensic-border text-left text-sm">
          <thead className="bg-forensic-surface">
            <tr>
              {columns.map((col) => (
                <th
                  key={col.key}
                  scope="col"
                  className={`px-4 py-3 text-xs font-semibold uppercase tracking-wider text-forensic-secondary ${
                    col.headerClassName || ""
                  }`}
                >
                  {col.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-forensic-border/70">
            {rows.map((row) => (
              <tr
                key={row[keyField]}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                className={
                  onRowClick
                    ? "cursor-pointer transition-colors hover:bg-forensic-elevated/70"
                    : "transition-colors hover:bg-forensic-elevated/40"
                }
              >
                {columns.map((col) => (
                  <td
                    key={col.key}
                    className={`px-4 py-3.5 align-middle text-forensic-ink ${
                      col.cellClassName || ""
                    }`}
                  >
                    {col.render ? col.render(row) : row[col.key]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
