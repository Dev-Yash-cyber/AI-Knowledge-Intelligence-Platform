import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { api } from "../api/client";

describe("Auth flow", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("signs in and loads workspaces", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "login").mockResolvedValue({
      access_token: "acc-1",
      refresh_token: "ref-1",
      token_type: "bearer",
      expires_in: 900,
      user: {
        id: "u1",
        email: "alice@example.com",
        full_name: "Alice",
        is_active: true,
        is_superuser: false,
        created_at: new Date().toISOString(),
      },
    });
    vi.spyOn(api, "listWorkspaces").mockResolvedValue({
      items: [
        {
          id: "ws1",
          name: "Personal Workspace",
          slug: "personal-u1",
          role: "owner",
          created_at: new Date().toISOString(),
        },
      ],
      meta: { total: 1, limit: 100, offset: 0 },
    });
    vi.spyOn(api, "listConversations").mockResolvedValue({
      items: [],
      meta: { total: 0, limit: 100, offset: 0 },
    });
    vi.spyOn(api, "listDocuments").mockResolvedValue({
      items: [],
      meta: { total: 0, limit: 200, offset: 0 },
    });

    render(<App />);
    await user.type(screen.getByLabelText("Email"), "alice@example.com");
    await user.type(screen.getByLabelText("Password"), "Password123!");
    await user.click(screen.getByRole("button", { name: "Sign In" }));

    await waitFor(() => {
      expect(screen.getByText("Personal Workspace (owner)")).toBeInTheDocument();
    });
  });
});
