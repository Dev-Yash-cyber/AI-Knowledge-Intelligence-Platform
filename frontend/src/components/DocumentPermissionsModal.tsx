import { useEffect, useState } from "react";
import { Lock, Users, X } from "lucide-react";
import { api, ApiClientError } from "../api/client";
import type {
  DocumentResponse,
  DocumentVisibility,
  WorkspaceMemberResponse,
} from "../types/api";

interface DocumentPermissionsModalProps {
  workspaceId: string;
  document: DocumentResponse;
  onClose: () => void;
  onSaved: () => void;
}

export function DocumentPermissionsModal({
  workspaceId,
  document,
  onClose,
  onSaved,
}: DocumentPermissionsModalProps) {
  const [visibility, setVisibility] = useState<DocumentVisibility>(document.visibility);
  const [grantedIds, setGrantedIds] = useState<Set<string>>(new Set());
  const [members, setMembers] = useState<WorkspaceMemberResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.getDocumentPermissions(workspaceId, document.id),
      api.listMembers(workspaceId),
    ])
      .then(([perm, mem]) => {
        setVisibility(perm.visibility);
        setGrantedIds(new Set(perm.granted_user_ids));
        setMembers(mem.items);
      })
      .catch((err) =>
        setError(err instanceof ApiClientError ? err.message : "Failed to load permissions.")
      )
      .finally(() => setLoading(false));
  }, [workspaceId, document.id]);

  function toggleUser(userId: string) {
    setGrantedIds((prev) => {
      const next = new Set(prev);
      if (next.has(userId)) next.delete(userId);
      else next.add(userId);
      return next;
    });
  }

  async function handleSave() {
    setSaving(true);
    setError(null);
    try {
      await api.updateDocumentPermissions(
        workspaceId,
        document.id,
        visibility,
        Array.from(grantedIds)
      );
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save permissions.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
    >
      <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-700 dark:bg-slate-900">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="truncate text-base font-semibold">Access Control — {document.filename}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close permissions modal"
            className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {error && (
          <div className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950/50 dark:text-red-300">
            {error}
          </div>
        )}

        {loading ? (
          <p className="text-sm text-slate-500">Loading access settings...</p>
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setVisibility("workspace")}
                className={`flex items-center justify-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium ${
                  visibility === "workspace"
                    ? "border-brand-600 bg-brand-50 text-brand-700 dark:bg-brand-700/20 dark:text-blue-300"
                    : "border-slate-200 dark:border-slate-700"
                }`}
              >
                <Users className="h-4 w-4" /> Workspace
              </button>
              <button
                type="button"
                onClick={() => setVisibility("restricted")}
                className={`flex items-center justify-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium ${
                  visibility === "restricted"
                    ? "border-amber-600 bg-amber-50 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300"
                    : "border-slate-200 dark:border-slate-700"
                }`}
              >
                <Lock className="h-4 w-4" /> Restricted
              </button>
            </div>

            {visibility === "restricted" && (
              <div className="max-h-56 divide-y divide-slate-200 overflow-y-auto rounded-lg border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
                {members.map((m) => (
                  <label
                    key={m.user_id}
                    className="flex cursor-pointer items-center gap-3 px-3 py-2 hover:bg-slate-50 dark:hover:bg-slate-800/60"
                  >
                    <input
                      type="checkbox"
                      checked={grantedIds.has(m.user_id)}
                      onChange={() => toggleUser(m.user_id)}
                      className="h-4 w-4 rounded border-slate-300"
                    />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{m.full_name}</p>
                      <p className="truncate text-xs text-slate-500">{m.email}</p>
                    </div>
                  </label>
                ))}
              </div>
            )}

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm dark:border-slate-700"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => void handleSave()}
                className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save Permissions"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
