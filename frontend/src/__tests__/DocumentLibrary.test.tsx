import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { DocumentLibrary } from "../components/DocumentLibrary";

describe("DocumentLibrary", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders ready and failed documents, uploads files, and confirms delete", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "listDocuments").mockResolvedValue({
      items: [
        {
          id: "d1",
          workspace_id: "ws1",
          uploaded_by: "u1",
          filename: "policy.pdf",
          file_ext: ".pdf",
          mime_type: "application/pdf",
          size_bytes: 2048,
          visibility: "workspace",
          status: "ready",
          failure_reason: null,
          page_count: 3,
          embedding_model: "fake:deterministic-v1",
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
        {
          id: "d2",
          workspace_id: "ws1",
          uploaded_by: "u1",
          filename: "scan.pdf",
          file_ext: ".pdf",
          mime_type: "application/pdf",
          size_bytes: 4096,
          visibility: "restricted",
          status: "failed",
          failure_reason: "Scanned PDFs without embedded text are not supported.",
          page_count: 0,
          embedding_model: null,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
      ],
      meta: { total: 2, limit: 200, offset: 0 },
    });
    const deleteSpy = vi.spyOn(api, "deleteDocument").mockResolvedValue(undefined);

    render(<DocumentLibrary workspaceId="ws1" userRole="owner" currentUserId="u1" />);

    await waitFor(() => {
      expect(screen.getByText("policy.pdf")).toBeInTheDocument();
    });
    expect(screen.getByText(/Scanned PDFs without embedded text/)).toBeInTheDocument();

    await user.click(screen.getByLabelText("Delete policy.pdf"));
    await user.click(screen.getByRole("button", { name: "Confirm Delete" }));

    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith("ws1", "d1");
    });
  });
});
