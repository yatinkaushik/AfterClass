import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LandingAuthPage } from "@/pages/LandingAuthPage";
import { useAuthStore } from "@/stores/authStore";
import { apiFetch } from "@/lib/api";

describe("AfterClass Frontend", () => {
  beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
    useAuthStore.setState({ accessToken: null, refreshToken: null, sessionReady: false, sessionError: null, toasts: [] });
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: 1,
                slug: "srm-ktr",
                name: "SRM Institute of Science and Technology, Kattankulathur",
                short_name: "SRM KTR",
                email_domain: "srmist.edu.in",
                city: "Chennai",
                country: "India",
                spots_json: ["Java Green"],
                is_active: true,
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        )
      )
    );
  });

  it("renders AfterClass brand, tagline, and SRM KTR demo sign-in buttons", async () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <LandingAuthPage />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/Something more\s+than attendance\./);
    expect(screen.getByRole("button", { name: "Create an account" })).toBeVisible();
    expect(screen.queryByRole("button", { name: /Aarav Sharma/i })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /^Sign in$/ }));
    expect(await screen.findByRole("dialog", { name: "Welcome back." })).toBeVisible();
    expect(screen.getByRole("button", { name: /Aarav Sharma/i })).toBeVisible();
  });

  it("manages auth tokens in Zustand store", () => {
    useAuthStore.getState().setTokens("acc_123", "ref_456");
    expect(useAuthStore.getState().accessToken).toBe("acc_123");
    const persisted = JSON.parse(localStorage.getItem("afterclass-auth")!);
    expect(persisted.state).toEqual({ theme: expect.any(String) });
    useAuthStore.getState().logout();
    expect(useAuthStore.getState().accessToken).toBeNull();
  });

  it("keeps the signed-in state when an API fetch is interrupted", async () => {
    useAuthStore.setState({ accessToken: "live-access", refreshToken: "live-refresh", sessionReady: true });
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(apiFetch("/api/v1/profile/me")).rejects.toThrow(/check your connection/i);
    expect(useAuthStore.getState().accessToken).toBe("live-access");
    expect(useAuthStore.getState().sessionError).toMatch(/session has not been cleared/i);
  });

  it("preserves a browser session during temporary session-endpoint failure", async () => {
    useAuthStore.setState({ accessToken: "saved-access", refreshToken: "saved-refresh", sessionReady: false });
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await useAuthStore.getState().restoreSession();
    expect(useAuthStore.getState().accessToken).toBe("saved-access");
    expect(useAuthStore.getState().sessionReady).toBe(false);
    expect(useAuthStore.getState().sessionError).toMatch(/Connection interrupted/i);
  });
});
