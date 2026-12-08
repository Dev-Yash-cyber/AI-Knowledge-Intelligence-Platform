import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Eye,
  FileText,
  Lock,
  RefreshCw,
  Shield,
  Trash2,
  Upload,
} from "lucide-react";
import { api, ApiClientError } from "../api/client";
import type { DocumentResponse, DocumentVisibility, WorkspaceRole } from "../types/api";
import { DocumentPageModal } from "./DocumentPageModal";
import { DocumentPermissionsModal } from "./DocumentPermissionsModal";

interface DocumentLibraryProps {
  workspaceId: string;
  userRole: WorkspaceRole;
  currentUserId: string;
}

export function DocumentLibrary({
  workspaceId,
  userRole,
  currentUserId,
}: DocumentLibraryProps) {
  const [documents, setDocuments] = useState<DocumentResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [visibility, setVisibility] = useState<DocumentVisibility>("workspace");
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [permDoc, setPermDoc] = useState<DocumentResponse | null>(null);
  const [viewPageDocId, setViewPageDocId] = useState<string | null>(null);

  const loadDocs = useCallback(async () => {
    try {
      const res = await api.listDocuments(workspaceId);
      setDocuments(res.items);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load documents.");
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    setLoading(true);
    void loadDocs();
  }, [loadDocs]);

  // Poll while any document is queued or processing
  useEffect(() => {
    const hasPending = documents.some((d) => d.status === "queued" || d.status === "processing");
    if (!hasPending) return;
    const timer = window.setInterval(() => {
      void loadDocs();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [documents, loadDocs]);

  async function handleFiles(files: FileList | null) {
    if (!files || files.length === 0) return;
    setUploading(true);
    setError(null);
    try {
      for (const file of Array.from(files)) {
        await api.uploadDocument(workspaceId, file, visibility);
      }
      await loadDocs();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(docId: string) {
    setError(null);
    try {
      await api.deleteDocument(workspaceId, docId);
      setConfirmDeleteId(null);
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Delete failed.");
    }
  }

  async function handleReprocess(docId: string) {
    setError(null);
    try {
      const updated = await api.reprocessDocument(workspaceId, docId);
      setDocuments((prev) => prev.map((d) => (d.id === docId ? updated : d)));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Reprocess failed.");
    }
  }

  function statusBadge(doc: DocumentResponse) {
    if (doc.status === "ready") {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-medium text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
          <CheckCircle2 className="h-3.5 w-3.5" /> Ready ({doc.page_count}p)
        </span>
      );
    }
    if (doc.status === "failed") {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-medium text-red-800 dark:bg-red-950 dark:text-red-300">
          <AlertCircle className="h-3.5 w-3.5" /> Failed
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-blue-100 px-2.5 py-0.5 text-xs font-medium text-blue-800 dark:bg-blue-950 dark:text-blue-300">
        <Clock className="h-3.5 w-3.5 animate-pulse" /> {doc.status}
      </span>
    );
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Document Library</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Upload PDF, DOCX, or TXT files and manage per-document retrieval permissions.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadDocs()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:hover:bg-slate-800"
        >
          <RefreshCw className="h-4 w-4" /> Refresh
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300"
        >
          {error}
        </div>
      )}

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          void handleFiles(e.dataTransfer.files);
        }}
        className={`rounded-xl border-2 border-dashed p-6 text-center transition ${
          dragActive
            ? "border-brand-600 bg-brand-50 dark:bg-brand-700/10"
            : "border-slate-300 bg-white dark:border-slate-700 dark:bg-slate-900"
        }`}
      >
        <Upload className="mx-auto mb-2 h-8 w-8 text-slate-400" />
        <p className="text-sm font-medium">
          Drag & drop PDF, DOCX, or TXT files here, or choose from disk
        </p>
        <div className="mt-4 flex flex-wrap items-center justify-center gap-3">
          <select
            aria-label="Upload visibility"
            value={visibility}
            onChange={(e) => setVisibility(e.target.value as DocumentVisibility)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
          >
            <option value="workspace">Visibility: Workspace</option>
            <option value="restricted">Visibility: Restricted (Only Me)</option>
          </select>
          <label className="cursor-pointer rounded-lg bg-brand-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-brand-700">
            {uploading ? "Uploading..." : "Select File"}
            <input
              type="file"
              accept=".pdf,.docx,.txt"
              multiple
              disabled={uploading}
              onChange={(e) => void handleFiles(e.target.files)}
              className="sr-only"
            />
          </label>
        </div>
      </div>

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900">
          Loading documents...
        </div>
      ) : documents.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center dark:border-slate-800 dark:bg-slate-900">
          <FileText className="mx-auto mb-2 h-9 w-9 text-slate-400" />
          <p className="text-sm font-medium">No documents uploaded yet</p>
          <p className="mt-1 text-xs text-slate-500">
            Upload a PDF, DOCX, or TXT file above to start asking grounded questions.
          </p>
        </div>
      ) : (
        <div className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
          {documents.map((doc) => {
            const canManage =
              doc.uploaded_by === currentUserId || userRole === "owner" || userRole === "admin";
            return (
              <div
                key={doc.id}
                className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="truncate font-medium">{doc.filename}</span>
                    {statusBadge(doc)}
                    {doc.visibility === "restricted" && (
                      <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                        <Lock className="h-3 w-3" /> Restricted
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500">
                    {(doc.size_bytes / 1024).toFixed(1)} KB • {doc.file_ext.toUpperCase()}
                    {doc.embedding_model ? ` • ${doc.embedding_model}` : ""}
                  </p>
                  {doc.status === "failed" && doc.failure_reason && (
                    <p className="text-xs text-red-600 dark:text-red-400">
                      Reason: {doc.failure_reason}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {doc.status === "ready" && (
                    <button
                      type="button"
                      onClick={() => setViewPageDocId(doc.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      <Eye className="h-3.5 w-3.5" /> View Pages
                    </button>
                  )}
                  {canManage && (doc.status === "queued" || doc.status === "failed") && (
                    <button
                      type="button"
                      onClick={() => void handleReprocess(doc.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-brand-200 bg-brand-50 px-2.5 py-1.5 text-xs font-medium text-brand-700 hover:bg-brand-100 dark:border-brand-700 dark:bg-brand-700/20 dark:text-blue-300"
                    >
                      <RefreshCw className="h-3.5 w-3.5" /> Process Now
                    </button>
                  )}
                  {canManage && (
                    <button
                      type="button"
                      onClick={() => setPermDoc(doc)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      <Shield className="h-3.5 w-3.5" /> Access
                    </button>
                  )}
                  {canManage &&
                    (confirmDeleteId === doc.id ? (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => void handleDelete(doc.id)}
                          className="rounded-lg bg-red-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-red-700"
                        >
                          Confirm Delete
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs dark:border-slate-700"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(doc.id)}
                        aria-label={`Delete ${doc.filename}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-red-200 px-2.5 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 dark:border-red-900 dark:text-red-400 dark:hover:bg-red-950/40"
                      >
                        <Trash2 className="h-3.5 w-3.5" /> Delete
                      </button>
                    ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {permDoc && (
        <DocumentPermissionsModal
          workspaceId={workspaceId}
          document={permDoc}
          onClose={() => setPermDoc(null)}
          onSaved={() => void loadDocs()}
        />
      )}

      {viewPageDocId && (
        <DocumentPageModal
          workspaceId={workspaceId}
          documentId={viewPageDocId}
          initialPage={1}
          onClose={() => setViewPageDocId(null)}
        />
      )}
    </div>
  );
}
