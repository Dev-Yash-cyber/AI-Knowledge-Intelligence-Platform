import { BookOpen, FileText, X } from "lucide-react";
import type { CitationResponse } from "../types/api";

interface CitationPanelProps {
  citation: CitationResponse;
  onClose: () => void;
  onInspectPage: (documentId: string, pageNumber: number, quote: string) => void;
}

export function CitationPanel({ citation, onClose, onInspectPage }: CitationPanelProps) {
  return (
    <aside
      aria-label="Citation Details"
      className="flex w-full shrink-0 flex-col border-t border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 lg:w-80 lg:border-l lg:border-t-0"
    >
      <div className="mb-3 flex items-center justify-between">
        <h3 className="flex items-center gap-1.5 text-sm font-semibold">
          <FileText className="h-4 w-4 text-brand-600" />
          Source Citation [{citation.citation_index}]
        </h3>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close citation panel"
          className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="space-y-4 text-sm">
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
          <p className="font-medium">{citation.document_name}</p>
          <p className="text-xs text-slate-500">Page {citation.page_number}</p>
        </div>

        <div>
          <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">
            Verified Claim
          </p>
          <p className="text-slate-700 dark:text-slate-300">{citation.claim_text}</p>
        </div>

        <div>
          <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">
            Supporting Passage
          </p>
          <blockquote className="rounded-lg border-l-4 border-amber-400 bg-amber-50 p-3 text-xs leading-relaxed text-slate-900 dark:bg-amber-950/40 dark:text-amber-100">
            “{citation.quote}”
          </blockquote>
        </div>

        {citation.document_id && (
          <button
            type="button"
            onClick={() =>
              onInspectPage(citation.document_id!, citation.page_number, citation.quote)
            }
            className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-brand-600 px-3 py-2 text-xs font-medium text-white hover:bg-brand-700"
          >
            <BookOpen className="h-3.5 w-3.5" /> Open Page {citation.page_number} Context
          </button>
        )}
      </div>
    </aside>
  );
}
