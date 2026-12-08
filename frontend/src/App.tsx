import React, { useEffect, useState } from "react";
import { api, ApiClientError } from "./api/client";
import { AdminDashboard } from "./components/AdminDashboard";
import { ChatWorkspace } from "./components/ChatWorkspace";
import { DocumentLibrary } from "./components/DocumentLibrary";
import { Layout, type NavTab } from "./components/Layout";
import { WorkspaceModal } from "./components/WorkspaceModal";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import type { WorkspaceResponse } from "./types/api";

function AuthScreen() {
  const { login, register, sessionExpired } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, fullName, password);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-brand-600 text-lg font-bold text-white">
            AI
          </div>
          <h1 className="text-xl font-bold">AI Knowledge Intelligence</h1>
          <p className="mt-1 text-xs text-slate-500">
            Permission-enforced RAG assistant with verified source citations
          </p>
        </div>

        {sessionExpired && (
          <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
            Your session expired. Please sign in again.
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
          >
            {error}
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          {mode === "register" && (
            <div>
              <label htmlFor="full-name" className="mb-1 block text-xs font-medium">
                Full Name
              </label>
              <input
                id="full-name"
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
                minLength={2}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            </div>
          )}

          <div>
            <label htmlFor="email" className="mb-1 block text-xs font-medium">
              Email
            </label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>

          <div>
            <label htmlFor="password" className="mb-1 block text-xs font-medium">
              Password
            </label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={8}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-brand-600 py-2.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50"
          >
            {submitting
              ? "Please wait..."
              : mode === "login"
                ? "Sign In"
                : "Create Account"}
          </button>
        </form>

        <p className="mt-4 text-center text-xs text-slate-500">
          {mode === "login" ? "Need an account?" : "Already have an account?"}{" "}
          <button
            type="button"
            onClick={() => {
              setMode((m) => (m === "login" ? "register" : "login"));
              setError(null);
            }}
            className="font-medium text-brand-600 hover:underline dark:text-blue-400"
          >
            {mode === "login" ? "Register" : "Sign In"}
          </button>
        </p>
      </div>
    </div>
  );
}

function AuthenticatedApp() {
  const { user } = useAuth();
  const [workspaces, setWorkspaces] = useState<WorkspaceResponse[]>([]);
  const [activeWorkspace, setActiveWorkspace] = useState<WorkspaceResponse | null>(null);
  const [activeTab, setActiveTab] = useState<NavTab>("chat");
  const [wsModal, setWsModal] = useState<"create" | "members" | null>(null);
  const [loadingWs, setLoadingWs] = useState(true);

  useEffect(() => {
    setLoadingWs(true);
    api
      .listWorkspaces()
      .then((res) => {
        setWorkspaces(res.items);
        setActiveWorkspace((prev) => {
          if (prev && res.items.some((w) => w.id === prev.id)) return prev;
          return res.items[0] ?? null;
        });
      })
      .finally(() => setLoadingWs(false));
  }, []);

  if (!user) return null;

  if (loadingWs) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading workspace...
      </div>
    );
  }

  return (
    <>
      <Layout
        workspaces={workspaces}
        activeWorkspace={activeWorkspace}
        onSelectWorkspace={(ws) => {
          setActiveWorkspace(ws);
          if (activeTab === "admin" && ws.role === "member") {
            setActiveTab("chat");
          }
        }}
        onOpenWorkspaceModal={(mode) => setWsModal(mode)}
        activeTab={activeTab}
        onSelectTab={setActiveTab}
      >
        {!activeWorkspace ? (
          <div className="p-8 text-center text-sm text-slate-500">
            Create a workspace to begin uploading documents.
          </div>
        ) : activeTab === "documents" ? (
          <DocumentLibrary
            workspaceId={activeWorkspace.id}
            userRole={activeWorkspace.role}
            currentUserId={user.id}
          />
        ) : activeTab === "admin" ? (
          <AdminDashboard workspaceId={activeWorkspace.id} />
        ) : (
          <ChatWorkspace workspaceId={activeWorkspace.id} />
        )}
      </Layout>

      {wsModal && (
        <WorkspaceModal
          mode={wsModal}
          workspace={activeWorkspace}
          onClose={() => setWsModal(null)}
          onCreated={(ws) => {
            setWorkspaces((prev) => [...prev, ws]);
            setActiveWorkspace(ws);
          }}
        />
      )}
    </>
  );
}

function RootRouter() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Restoring session...
      </div>
    );
  }
  return user ? <AuthenticatedApp /> : <AuthScreen />;
}

export function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <RootRouter />
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
