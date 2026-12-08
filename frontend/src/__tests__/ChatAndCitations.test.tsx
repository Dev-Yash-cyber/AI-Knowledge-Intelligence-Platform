import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { ChatWorkspace } from "../components/ChatWorkspace";

describe("ChatWorkspace and Citations", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("displays cited answers, opens citation panel on click, and handles not-found state", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "listConversations").mockResolvedValue({
      items: [
        {
          id: "c1",
          workspace_id: "ws1",
          user_id: "u1",
          title: "Security Review",
          selected_document_ids: ["d1"],
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
      ],
      meta: { total: 1, limit: 100, offset: 0 },
    });
    vi.spyOn(api, "listDocuments").mockResolvedValue({
      items: [
        {
          id: "d1",
          workspace_id: "ws1",
          uploaded_by: "u1",
          filename: "security.pdf",
          file_ext: ".pdf",
          mime_type: "application/pdf",
          size_bytes: 1024,
          visibility: "workspace",
          status: "ready",
          failure_reason: null,
          page_count: 4,
          embedding_model: "fake:deterministic-v1",
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
      ],
      meta: { total: 1, limit: 200, offset: 0 },
    });
    vi.spyOn(api, "listMessages").mockResolvedValue([]);

    const askSpy = vi
      .spyOn(api, "askQuestionWithProgress")
      .mockResolvedValueOnce({
        conversation_id: "c1",
        user_message: {
          id: "m1",
          conversation_id: "c1",
          role: "user",
          content: "How often must keys rotate?",
          standalone_query: null,
          found: null,
          redacted: false,
          citations: [],
          prompt_tokens: 0,
          completion_tokens: 0,
          model_name: null,
          created_at: new Date().toISOString(),
        },
        assistant_message: {
          id: "m2",
          conversation_id: "c1",
          role: "assistant",
          content: "Keys rotate every 90 days. [1] (security.pdf, p. 2)",
          standalone_query: "How often must keys rotate?",
          found: true,
          redacted: false,
          citations: [
            {
              citation_index: 1,
              document_id: "d1",
              document_name: "security.pdf",
              page_number: 2,
              chunk_id: "ch1",
              quote: "All API keys must rotate every 90 days.",
              claim_text: "Keys rotate every 90 days.",
            },
          ],
          prompt_tokens: 50,
          completion_tokens: 12,
          model_name: "fake:extractive-v1",
          created_at: new Date().toISOString(),
        },
      })
      .mockResolvedValueOnce({
        conversation_id: "c1",
        user_message: {
          id: "m3",
          conversation_id: "c1",
          role: "user",
          content: "What is the cafeteria menu?",
          standalone_query: null,
          found: null,
          redacted: false,
          citations: [],
          prompt_tokens: 0,
          completion_tokens: 0,
          model_name: null,
          created_at: new Date().toISOString(),
        },
        assistant_message: {
          id: "m4",
          conversation_id: "c1",
          role: "assistant",
          content: "Not found in documents.",
          standalone_query: "What is the cafeteria menu?",
          found: false,
          redacted: false,
          citations: [],
          prompt_tokens: 0,
          completion_tokens: 0,
          model_name: null,
          created_at: new Date().toISOString(),
        },
      });

    render(<ChatWorkspace workspaceId="ws1" />);
    await waitFor(() => {
      expect(screen.getByText("security.pdf")).toBeInTheDocument();
    });

    const input = screen.getByPlaceholderText(/Ask a question/i);
    await user.type(input, "How often must keys rotate?");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    await waitFor(() => {
      expect(screen.getByText(/Keys rotate every 90 days/)).toBeInTheDocument();
    });
    expect(askSpy).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: /\[1\]/ }));
    expect(screen.getByText(/All API keys must rotate every 90 days\./)).toBeInTheDocument();

    await user.type(input, "What is the cafeteria menu?");
    await user.click(screen.getByRole("button", { name: "Send question" }));
    await waitFor(() => {
      expect(screen.getByText("Not found in your documents")).toBeInTheDocument();
    });
  });
});
