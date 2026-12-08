import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckSquare,
  FileSearch,
  Lock,
  MessageSquarePlus,
  Send,
  Square,
  Trash2,
} from "lucide-react";
import { api, ApiClientError } from "../api/client";
import type {
  CitationResponse,
  ConversationResponse,
  DocumentResponse,
  MessageResponseModel,
} from "../types/api";
import { CitationPanel } from "./CitationPanel";
import { DocumentPageModal } from "./DocumentPageModal";

interface ChatWorkspaceProps {
  workspaceId: string;
}

export function ChatWorkspace({ workspaceId }: ChatWorkspaceProps) {
  const [conversations, setConversations] = useState<ConversationResponse[]>([]);
  const [activeConv, setActiveConv] = useState<ConversationResponse | null>(null);
  const [messages, setMessages] = useState<MessageResponseModel[]>([]);
  const [readyDocs, setReadyDocs] = useState<DocumentResponse[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<Set<string>>(new Set());
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [progressStage, setProgressStage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<CitationResponse | null>(null);
  const [pageViewer, setPageViewer] = useState<{
    documentId: string;
    pageNumber: number;
    quote: string;
  } | null>(null);

  const loadWorkspaceChatData = useCallback(async () => {
    setLoading(true);
    try {
      const [convRes, docRes] = await Promise.all([
        api.listConversations(workspaceId),
        api.listDocuments(workspaceId),
      ]);
      const ready = docRes.items.filter((d) => d.status === "ready");
      setReadyDocs(ready);
      setConversations(convRes.items);
      if (convRes.items.length > 0) {
        const first = convRes.items[0];
        setActiveConv(first);
        setSelectedDocIds(
          new Set(
            first.selected_document_ids.length > 0
              ? first.selected_document_ids
              : ready.map((d) => d.id)
          )
        );
      } else {
        setActiveConv(null);
        setMessages([]);
        setSelectedDocIds(new Set(ready.map((d) => d.id)));
      }
      setError(null);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load chat workspace.");
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    void loadWorkspaceChatData();
  }, [loadWorkspaceChatData]);

  useEffect(() => {
    if (!activeConv) {
      setMessages([]);
      return;
    }
    api
      .listMessages(workspaceId, activeConv.id)
      .then((msgs) => setMessages(msgs))
      .catch((err) =>
        setError(err instanceof ApiClientError ? err.message : "Failed to load messages.")
      );
  }, [workspaceId, activeConv]);

  function toggleDoc(docId: string) {
    setSelectedDocIds((prev) => {
      const next = new Set(prev);
      if (next.has(docId)) next.delete(docId);
      else next.add(docId);
      return next;
    });
  }

  async function handleNewConversation() {
    setError(null);
    try {
      const created = await api.createConversation(
        workspaceId,
        "New Conversation",
        Array.from(selectedDocIds)
      );
      setConversations((prev) => [created, ...prev]);
      setActiveConv(created);
      setMessages([]);
      setActiveCitation(null);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create conversation.");
    }
  }

  async function handleDeleteConversation(convId: string) {
    try {
      await api.deleteConversation(workspaceId, convId);
      const remaining = conversations.filter((c) => c.id !== convId);
      setConversations(remaining);
      if (activeConv?.id === convId) {
        setActiveConv(remaining[0] ?? null);
        setActiveCitation(null);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to delete conversation.");
    }
  }

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || asking) return;
    setAsking(true);
    setError(null);
    setProgressStage("retrieving");
    try {
      let targetConv = activeConv;
      if (!targetConv) {
        targetConv = await api.createConversation(
          workspaceId,
          trimmed.slice(0, 80),
          Array.from(selectedDocIds)
        );
        setConversations((prev) => [targetConv!, ...prev]);
        setActiveConv(targetConv);
      }

      const scopeList = Array.from(selectedDocIds);
      const resp = await api.askQuestionWithProgress(
        workspaceId,
        targetConv.id,
        trimmed,
        scopeList,
        (stage) => setProgressStage(stage)
      );
      setMessages((prev) => [...prev, resp.user_message, resp.assistant_message]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Question failed.");
    } finally {
      setAsking(false);
      setProgressStage(null);
    }
  }

  return (
    <div className="flex h-full min-h-[540px] flex-col overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 lg:flex-row">
      {/* Left rail: conversations & document multi-select */}
      <aside className="flex w-full shrink-0 flex-col border-b border-slate-200 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-950/60 lg:w-72 lg:border-b-0 lg:border-r">
        <button
          type="button"
          onClick={() => void handleNewConversation()}
          className="mb-3 flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-3 py-2 text-sm font-medium text-white hover:bg-brand-700"
        >
          <MessageSquarePlus className="h-4 w-4" /> New Chat
        </button>

        <div className="mb-4 max-h-44 space-y-1 overflow-y-auto">
          <p className="px-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Conversations
          </p>
          {conversations.length === 0 ? (
            <p className="px-2 py-2 text-xs text-slate-500">No conversations yet.</p>
          ) : (
            conversations.map((c) => (
              <div
                key={c.id}
                className={`flex items-center justify-between rounded-lg px-2.5 py-1.5 text-sm ${
                  activeConv?.id === c.id
                    ? "bg-brand-100 font-medium text-brand-700 dark:bg-brand-700/20 dark:text-blue-300"
                    : "hover:bg-slate-200/60 dark:hover:bg-slate-800"
                }`}
              >
                <button
                  type="button"
                  onClick={() => {
                    setActiveConv(c);
                    setActiveCitation(null);
                    if (c.selected_document_ids.length > 0) {
                      setSelectedDocIds(new Set(c.selected_document_ids));
                    }
                  }}
                  className="min-w-0 flex-1 truncate text-left"
                >
                  {c.title}
                </button>
                <button
                  type="button"
                  onClick={() => void handleDeleteConversation(c.id)}
                  aria-label={`Delete conversation ${c.title}`}
                  className="ml-1 rounded p-1 text-slate-400 hover:text-red-600"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto border-t border-slate-200 pt-3 dark:border-slate-800">
          <div className="mb-2 flex items-center justify-between px-1">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Scoped Documents ({selectedDocIds.size}/{readyDocs.length})
            </span>
            {readyDocs.length > 0 && (
              <button
                type="button"
                onClick={() =>
                  setSelectedDocIds(
                    selectedDocIds.size === readyDocs.length
                      ? new Set()
                      : new Set(readyDocs.map((d) => d.id))
                  )
                }
                className="text-[11px] text-brand-600 hover:underline dark:text-blue-400"
              >
                {selectedDocIds.size === readyDocs.length ? "Clear" : "All"}
              </button>
            )}
          </div>
          {readyDocs.length === 0 ? (
            <p className="px-1 text-xs text-slate-500">
              No ready documents. Upload and index files in Document Library first.
            </p>
          ) : (
            <div className="space-y-1">
              {readyDocs.map((doc) => {
                const checked = selectedDocIds.has(doc.id);
                return (
                  <button
                    key={doc.id}
                    type="button"
                    onClick={() => toggleDoc(doc.id)}
                    className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-xs hover:bg-slate-200/60 dark:hover:bg-slate-800"
                  >
                    {checked ? (
                      <CheckSquare className="h-4 w-4 shrink-0 text-brand-600" />
                    ) : (
                      <Square className="h-4 w-4 shrink-0 text-slate-400" />
                    )}
                    <span className="truncate">{doc.filename}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </aside>

      {/* Center chat stream */}
      <section className="flex min-w-0 flex-1 flex-col">
        {error && (
          <div
            role="alert"
            className="border-b border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
          >
            {error}
          </div>
        )}

        <div className="flex-1 space-y-4 overflow-y-auto p-4 md:p-6">
          {loading ? (
            <p className="text-sm text-slate-500">Loading conversation...</p>
          ) : messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center py-12 text-center">
              <FileSearch className="mb-3 h-10 w-10 text-slate-300 dark:text-slate-600" />
              <p className="text-sm font-medium">Ask a question across your selected documents</p>
              <p className="mt-1 max-w-md text-xs text-slate-500">
                Every claim is verified against retrieved passages and cites its exact source
                document and page number.
              </p>
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                {msg.role === "user" ? (
                  <div className="max-w-xl rounded-2xl bg-brand-600 px-4 py-2.5 text-sm text-white">
                    {msg.content}
                  </div>
                ) : msg.redacted ? (
                  <div className="max-w-2xl rounded-xl border border-slate-200 bg-slate-100 p-4 text-sm text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
                    <div className="flex items-center gap-2 font-medium">
                      <Lock className="h-4 w-4 text-amber-600" />
                      Response Redacted
                    </div>
                    <p className="mt-1 text-xs">{msg.content}</p>
                  </div>
                ) : msg.found === false ? (
                  <div className="max-w-2xl rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
                    <div className="flex items-center gap-2 font-semibold">
                      <AlertTriangle className="h-4 w-4" />
                      Not found in your documents
                    </div>
                    <p className="mt-1 text-xs leading-relaxed">{msg.content}</p>
                  </div>
                ) : (
                  <div className="max-w-2xl space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm dark:border-slate-800 dark:bg-slate-950">
                    <p className="leading-relaxed whitespace-pre-wrap">{msg.content}</p>
                    {msg.citations.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 border-t border-slate-200 pt-2.5 dark:border-slate-800">
                        {msg.citations.map((cit) => (
                          <button
                            key={`${msg.id}-cit-${cit.citation_index}`}
                            type="button"
                            onClick={() => setActiveCitation(cit)}
                            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium transition ${
                              activeCitation?.chunk_id === cit.chunk_id &&
                              activeCitation?.citation_index === cit.citation_index
                                ? "border-brand-600 bg-brand-600 text-white"
                                : "border-slate-300 bg-white text-slate-700 hover:border-brand-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                            }`}
                          >
                            <span>[{cit.citation_index}]</span>
                            <span className="max-w-[140px] truncate">{cit.document_name}</span>
                            <span className="text-[11px] opacity-75">p.{cit.page_number}</span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))
          )}
          {asking && (
            <div className="flex justify-start">
              <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                Pipeline stage: <span className="font-semibold capitalize">{progressStage}</span>...
              </div>
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => void handleAsk(e)}
          className="flex items-center gap-2 border-t border-slate-200 p-3 dark:border-slate-800"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={
              selectedDocIds.size === 0
                ? "Select at least one document to scope your question..."
                : "Ask a question about the selected documents..."
            }
            disabled={asking}
            className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800"
          />
          <button
            type="submit"
            disabled={asking || !question.trim()}
            aria-label="Send question"
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50"
          >
            <Send className="h-4 w-4" /> Ask
          </button>
        </form>
      </section>

      {activeCitation && (
        <CitationPanel
          citation={activeCitation}
          onClose={() => setActiveCitation(null)}
          onInspectPage={(documentId, pageNumber, quote) =>
            setPageViewer({ documentId, pageNumber, quote })
          }
        />
      )}

      {pageViewer && (
        <DocumentPageModal
          workspaceId={workspaceId}
          documentId={pageViewer.documentId}
          initialPage={pageViewer.pageNumber}
          highlightQuote={pageViewer.quote}
          onClose={() => setPageViewer(null)}
        />
      )}
    </div>
  );
}
