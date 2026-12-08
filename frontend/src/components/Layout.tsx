import React, { useState } from "react";
import {
  BarChart3,
  BookOpen,
  Building2,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  Plus,
  Sun,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import type { WorkspaceResponse } from "../types/api";

export type NavTab = "documents" | "chat" | "admin";

interface LayoutProps {
  workspaces: WorkspaceResponse[];
  activeWorkspace: WorkspaceResponse | null;
  onSelectWorkspace: (ws: WorkspaceResponse) => void;
  onOpenWorkspaceModal: (mode: "create" | "members") => void;
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  children: React.ReactNode;
}

export function Layout({
  workspaces,
  activeWorkspace,
  onSelectWorkspace,
  onOpenWorkspaceModal,
  activeTab,
  onSelectTab,
  children,
}: LayoutProps) {
  const { user, logout } = useAuth();
  const { dark, toggle } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);

  const canManageWorkspace =
    activeWorkspace?.role === "owner" || activeWorkspace?.role === "admin";

  const navItems: { id: NavTab; label: string; icon: React.ReactNode; visible: boolean }[] = [
    {
      id: "chat",
      label: "Conversational Search",
      icon: <MessageSquare className="h-4 w-4" />,
      visible: true,
    },
    {
      id: "documents",
      label: "Document Library",
      icon: <BookOpen className="h-4 w-4" />,
      visible: true,
    },
    {
      id: "admin",
      label: "Admin Analytics",
      icon: <BarChart3 className="h-4 w-4" />,
      visible: canManageWorkspace,
    },
  ];

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between p-4">
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-white font-bold text-sm">
              AI
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight">Knowledge Intel</p>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Grounded RAG Assistant
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="rounded p-1 text-slate-500 lg:hidden"
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
            <span>Workspace</span>
            <button
              type="button"
              onClick={() => onOpenWorkspaceModal("create")}
              className="inline-flex items-center gap-1 text-brand-600 hover:underline dark:text-blue-400"
            >
              <Plus className="h-3.5 w-3.5" /> New
            </button>
          </div>
          <div className="relative">
            <select
              aria-label="Select active workspace"
              value={activeWorkspace?.id ?? ""}
              onChange={(e) => {
                const found = workspaces.find((w) => w.id === e.target.value);
                if (found) onSelectWorkspace(found);
              }}
              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium focus:border-brand-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900"
            >
              {workspaces.map((ws) => (
                <option key={ws.id} value={ws.id}>
                  {ws.name} ({ws.role})
                </option>
              ))}
            </select>
          </div>
          {activeWorkspace && (
            <button
              type="button"
              onClick={() => onOpenWorkspaceModal("members")}
              className="flex w-full items-center gap-2 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <Users className="h-3.5 w-3.5" />
              {canManageWorkspace ? "Manage Members" : "View Members"}
            </button>
          )}
        </div>

        <nav className="space-y-1" aria-label="Main navigation">
          {navItems
            .filter((item) => item.visible)
            .map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectTab(item.id);
                  setMobileOpen(false);
                }}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  activeTab === item.id
                    ? "bg-brand-600 text-white"
                    : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                }`}
              >
                {item.icon}
                {item.label}
              </button>
            ))}
        </nav>
      </div>

      <div className="space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800">
        <div className="flex items-center justify-between">
          <div className="min-w-0">
            <p className="truncate text-sm font-medium">{user?.full_name}</p>
            <p className="truncate text-xs text-slate-500 dark:text-slate-400">{user?.email}</p>
          </div>
          <button
            type="button"
            onClick={toggle}
            aria-label="Toggle color theme"
            className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
        <button
          type="button"
          onClick={() => void logout()}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          <LogOut className="h-3.5 w-3.5" /> Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50 dark:bg-slate-950">
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 lg:block">
        {sidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/50"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 w-64 bg-white dark:bg-slate-900">{sidebarContent}</aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-2.5 dark:border-slate-800 dark:bg-slate-900 lg:hidden">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation menu"
            className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="flex items-center gap-1.5 text-sm font-semibold">
            <Building2 className="h-4 w-4 text-brand-600" />
            {activeWorkspace?.name ?? "Knowledge Intel"}
          </span>
          <div className="w-8" />
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto p-4 md:p-6">{children}</main>
      </div>
    </div>
  );
}
