import { useState } from "react";

export function formatInrFromPaise(paise: number | undefined | null): string {
  if (typeof paise !== "number" || !Number.isFinite(paise)) return "--";
  const rupees = paise / 100;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: rupees % 1 === 0 ? 0 : 2,
  }).format(rupees);
}

export function ConfirmActionBar({
  prompt,
  confirmLabel,
  cancelLabel = "Cancel",
  onConfirm,
  onCancel,
  busy = false,
}: {
  prompt: string;
  confirmLabel: string;
  cancelLabel?: string;
  onConfirm: () => void | Promise<void>;
  onCancel: () => void;
  busy?: boolean;
}) {
  const [checked, setChecked] = useState(false);

  return (
    <div
      role="region"
      aria-label="Action confirmation"
      className="rounded-lg border border-warn bg-surface-1 p-3 flex flex-col gap-2"
    >
      <p className="text-sm font-medium text-ink">{prompt}</p>
      <label className="flex items-center gap-2 text-xs text-ink cursor-pointer">
        <input
          type="checkbox"
          className="h-4 w-4"
          checked={checked}
          onChange={(e) => setChecked(e.target.checked)}
        />
        <span>I confirm this action and understand it will be recorded in the activity log.</span>
      </label>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="btn btn-primary min-h-[44px] text-xs whitespace-nowrap"
          disabled={!checked || busy}
          onClick={() => void onConfirm()}
        >
          {busy ? "Processing..." : confirmLabel}
        </button>
        <button
          type="button"
          className="btn min-h-[44px] text-xs whitespace-nowrap"
          onClick={onCancel}
        >
          {cancelLabel}
        </button>
      </div>
    </div>
  );
}

export function QueuePagination({
  total,
  limit,
  offset,
  onPageChange,
}: {
  total: number;
  limit: number;
  offset: number;
  onPageChange: (nextOffset: number) => void;
}) {
  if (total <= limit) return null;
  const page = Math.floor(offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));
  return (
    <div className="flex items-center justify-between gap-2 pt-2 border-t border-hairline text-xs text-ink-muted">
      <span className="tabular">
        Showing {offset + 1} to {Math.min(offset + limit, total)} of {total}
      </span>
      <div className="flex gap-2">
        <button
          type="button"
          className="btn min-h-[44px] text-xs"
          disabled={offset <= 0}
          onClick={() => onPageChange(Math.max(0, offset - limit))}
        >
          Previous
        </button>
        <span className="self-center tabular">
          Page {page} / {totalPages}
        </span>
        <button
          type="button"
          className="btn min-h-[44px] text-xs"
          disabled={offset + limit >= total}
          onClick={() => onPageChange(offset + limit)}
        >
          Next
        </button>
      </div>
    </div>
  );
}
