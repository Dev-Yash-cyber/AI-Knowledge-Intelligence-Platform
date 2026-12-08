import React, { useEffect, useState } from "react";
import { Trash2, UserPlus, X } from "lucide-react";
import { api, ApiClientError } from "../api/client";
import type {
  WorkspaceMemberResponse,
  WorkspaceResponse,
  WorkspaceRole,
} from "../types/api";

interface WorkspaceModalProps {
  mode: "create" | "members";
  workspace: WorkspaceResponse | null;
  onClose: () => void;
  onCreated: (ws: WorkspaceResponse) => void;
}

export function WorkspaceModal({ mode, workspace, onClose, onCreated }: WorkspaceModalProps) {
  const [name, setName] = useState("");
  const [members, setMembers] = useState<WorkspaceMemberResponse[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<WorkspaceRole>("member");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canAdmin = workspace?.role === "owner" || workspace?.role === "admin";
  const isOwner = workspace?.role === "owner";

  useEffect(() => {
    if (mode === "members" && workspace) {
      setLoading(true);
      api
        .listMembers(workspace.id)
        .then((res) => setMembers(res.items))
        .catch((err) =>
          setError(err instanceof ApiClientError ? err.message : "Failed to load members.")
        )
        .finally(() => setLoading(false));
    }
  }, [mode, workspace]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const ws = await api.createWorkspace(name.trim());
      onCreated(ws);
      onClose();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not create workspace.");
    } finally {
      setLoading(false);
    }
  }

  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    if (!workspace || !inviteEmail.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const added = await api.addMember(workspace.id, inviteEmail.trim(), inviteRole);
      setMembers((prev) => [...prev, added]);
      setInviteEmail("");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not add member.");
    } finally {
      setLoading(false);
    }
  }

  async function handleRoleChange(userId: string, role: WorkspaceRole) {
    if (!workspace) return;
    setError(null);
    try {
      const updated = await api.updateMemberRole(workspace.id, userId, role);
      setMembers((prev) => prev.map((m) => (m.user_id === userId ? updated : m)));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to update role.");
    }
  }

  async function handleRemove(userId: string) {
    if (!workspace) return;
    setError(null);
    try {
      await api.removeMember(workspace.id, userId);
      setMembers((prev) => prev.filter((m) => m.user_id !== userId));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to remove member.");
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
    >
      <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-700 dark:bg-slate-900">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">
            {mode === "create" ? "Create Workspace" : `Members — ${workspace?.name ?? ""}`}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
            {error}
          </div>
        )}

        {mode === "create" ? (
          <form onSubmit={(e) => void handleCreate(e)} className="space-y-4">
            <div>
              <label htmlFor="ws-name" className="mb-1 block text-sm font-medium">
                Workspace Name
              </label>
              <input
                id="ws-name"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g., Security & Compliance"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
                required
                minLength={2}
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm dark:border-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={loading}
                className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50"
              >
                {loading ? "Creating..." : "Create"}
              </button>
            </div>
          </form>
        ) : (
          <div className="space-y-4">
            {canAdmin && (
              <form onSubmit={(e) => void handleInvite(e)} className="flex flex-wrap gap-2">
                <input
                  type="email"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder="user@company.com"
                  className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
                  required
                />
                <select
                  value={inviteRole}
                  onChange={(e) => setInviteRole(e.target.value as WorkspaceRole)}
                  className="rounded-lg border border-slate-300 px-2.5 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="member">member</option>
                  <option value="admin">admin</option>
                </select>
                <button
                  type="submit"
                  disabled={loading}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-2 text-sm font-medium text-white hover:bg-brand-700"
                >
                  <UserPlus className="h-4 w-4" /> Add
                </button>
              </form>
            )}

            <div className="max-h-64 divide-y divide-slate-200 overflow-y-auto rounded-lg border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
              {loading && members.length === 0 ? (
                <p className="p-4 text-sm text-slate-500">Loading members...</p>
              ) : (
                members.map((m) => (
                  <div key={m.user_id} className="flex items-center justify-between gap-2 px-3 py-2.5">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{m.full_name}</p>
                      <p className="truncate text-xs text-slate-500">{m.email}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      {isOwner ? (
                        <select
                          aria-label={`Role for ${m.email}`}
                          value={m.role}
                          onChange={(e) =>
                            void handleRoleChange(m.user_id, e.target.value as WorkspaceRole)
                          }
                          className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
                        >
                          <option value="owner">owner</option>
                          <option value="admin">admin</option>
                          <option value="member">member</option>
                        </select>
                      ) : (
                        <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium dark:bg-slate-800">
                          {m.role}
                        </span>
                      )}
                      {canAdmin && m.role !== "owner" && (
                        <button
                          type="button"
                          onClick={() => void handleRemove(m.user_id)}
                          aria-label={`Remove ${m.email}`}
                          className="rounded p-1 text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
