import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { api, ApiClientError } from "../api/client";
import type { DocumentPageResponse } from "../types/api";

interface DocumentPageModalProps {
  workspaceId: string;
  documentId: string;
  initialPage: number;
  highlightQuote?: string;
  onClose: () => void;
}

export function DocumentPageModal({
  workspaceId,
  documentId,
  initialPage,
  highlightQuote,
  onClose,
}: DocumentPageModalProps) {
  const [pageNumber, setPageNumber] = useState(initialPage);
  const [pageData, setPageData] = useState<DocumentPageResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    api
      .getDocumentPage(workspaceId, documentId, pageNumber)
      .then((res) => setPageData(res))
      .catch((err) =>
        setError(err instanceof ApiClientError ? err.message : "Failed to load page.")
      )
      .finally(() => setLoading(false));
  }, [workspaceId, documentId, pageNumber]);

  function renderHighlighted(text: string): React.ReactNode {
    if (!highlightQuote) return text;
    const idx = text.toLowerCase().indexOf(highlightQuote.toLowerCase());
    if (idx === -1) return text;
    const before = text.slice(0, idx);
    const match = text.slice(idx, idx + highlightQuote.length);
    const after = text.slice(idx + highlightQuote.length);
    return (
      <>
        {before}
        <mark className="rounded bg-amber-200 px-0.5 text-slate-900 dark:bg-amber-400/80">
          {match}
        </mark>
        {after}
      </>
    );
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
    >
      <div className="flex max-h-[85vh] w-full max-w-2xl flex-col rounded-xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3 dark:border-slate-800">
          <div className="min-w-0">
            <h2 className="truncate text-base font-semibold">
              {pageData?.filename ?? "Document Page"}
            </h2>
            <p className="text-xs text-slate-500">
              Page {pageNumber} {pageData ? `of ${pageData.total_pages}` : ""}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={pageNumber <= 1}
              onClick={() => setPageNumber((p) => Math.max(1, p - 1))}
              aria-label="Previous page"
              className="rounded border border-slate-200 p-1.5 disabled:opacity-40 dark:border-slate-700"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              disabled={!pageData || pageNumber >= pageData.total_pages}
              onClick={() => setPageNumber((p) => p + 1)}
              aria-label="Next page"
              className="rounded border border-slate-200 p-1.5 disabled:opacity-40 dark:border-slate-700"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close page viewer"
              className="rounded p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-5">
          {loading && <p className="text-sm text-slate-500">Loading page text...</p>}
          {error && <p className="text-sm text-red-600">{error}</p>}
          {!loading && !error && pageData && pageData.chunks.length === 0 && (
            <p className="text-sm text-slate-500">No text extracted on this page.</p>
          )}
          {!loading && !error && pageData && (
            <div className="space-y-4">
              {pageData.chunks.map((chunk) => (
                <div
                  key={chunk.chunk_id}
                  className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm leading-relaxed whitespace-pre-wrap dark:border-slate-800 dark:bg-slate-950"
                >
                  {renderHighlighted(chunk.content)}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
