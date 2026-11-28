import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LandingAuthPage } from "@/pages/LandingAuthPage";
import { useAuthStore } from "@/stores/authStore";

describe("AfterClass Frontend", () => {
  beforeEach(() => {
    useAuthStore.setState({ accessToken: null, refreshToken: null, toasts: [] });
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

    expect(screen.getByText("AfterClass")).toBeInTheDocument();
    expect(screen.getByText("Something more than attendance.")).toBeInTheDocument();
    expect(screen.getByText(/Aarav Sharma/i)).toBeInTheDocument();
  });

  it("manages auth tokens in Zustand store", () => {
    useAuthStore.getState().setTokens("acc_123", "ref_456");
    expect(useAuthStore.getState().accessToken).toBe("acc_123");
    useAuthStore.getState().logout();
    expect(useAuthStore.getState().accessToken).toBeNull();
  });
});
