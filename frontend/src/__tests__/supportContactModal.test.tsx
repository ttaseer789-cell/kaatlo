import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import { supportApi } from "@/api/supportApi";
import { Footer } from "@/components/landing/Footer";
import { SupportContactProvider } from "@/components/support/SupportContactProvider";
import { ToastProvider } from "@/components/ui/ToastProvider";
import { AuthProvider } from "@/context/AuthContext";
import { HelpPage } from "@/pages/dashboard/HelpPage";
import { TermsPage } from "@/pages/legal/TermsPage";

vi.mock("@marsidev/react-turnstile", () => ({
  Turnstile: function MockTurnstile(props: { onSuccess?: (token: string) => void }) {
    return (
      <button type="button" onClick={() => props.onSuccess?.("tok-support-123")}>
        Complete Human Verification
      </button>
    );
  },
}));

vi.mock("@/api/authApi", () => ({
  authApi: {
    me: vi.fn().mockResolvedValue(null),
  },
}));

vi.mock("@/api/supportApi", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/supportApi")>();
  return {
    ...actual,
    supportApi: {
      sendContact: vi.fn(),
    },
  };
});

function renderWithSupportProviders(node: React.ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <AuthProvider>
          <SupportContactProvider>
            <MemoryRouter>{node}</MemoryRouter>
          </SupportContactProvider>
        </AuthProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("Support and Copyright Contact modal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubEnv("VITE_TURNSTILE_SITE_KEY", "1x00000000000000000000AA");
  });

  it("replaces all mailto links with support@kaatlo.com modal triggers", () => {
    const { container } = renderWithSupportProviders(
      <>
        <HelpPage />
        <TermsPage />
        <Footer />
      </>,
    );

    expect(container.querySelectorAll('a[href^="mailto:"]').length).toBe(0);
    const triggers = screen.getAllByRole("button", { name: /support@kaatlo\.com/i });
    expect(triggers.length).toBe(4);
  });

  it("opens Contact Support modal on click, submits form, and handles 503 failure clearly", async () => {
    vi.mocked(supportApi.sendContact).mockResolvedValueOnce({
      message: "Thank you — your message has been sent to our support team.",
    });

    renderWithSupportProviders(<Footer />);

    fireEvent.click(screen.getByRole("button", { name: /support@kaatlo\.com/i }));
    expect(screen.getByRole("dialog")).toBeTruthy();

    fireEvent.change(screen.getByLabelText(/^name$/i), { target: { value: "Ali Raza" } });
    fireEvent.change(screen.getByLabelText(/^email$/i), { target: { value: "ali@example.com" } });
    fireEvent.change(screen.getByLabelText(/^message$/i), {
      target: { value: "Need help resetting my billing usage counter." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Complete Human Verification/i }));

    fireEvent.click(screen.getByRole("button", { name: /^submit$/i }));
    await waitFor(() =>
      expect(supportApi.sendContact).toHaveBeenCalledWith({
        name: "Ali Raza",
        email: "ali@example.com",
        message: "Need help resetting my billing usage counter.",
        topic: "support",
        turnstile_token: "tok-support-123",
      }),
    );
    expect(await screen.findByText("Message received")).toBeTruthy();

    // Open again and simulate fail-closed 503 error
    fireEvent.click(screen.getByRole("button", { name: /Send another message/i }));
    vi.mocked(supportApi.sendContact).mockRejectedValueOnce(
      new ApiError(503, "Support contact service is not configured. Please try again later."),
    );

    fireEvent.change(screen.getByLabelText(/^message$/i), {
      target: { value: "Second attempt message that should surface 503 error." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Complete Human Verification/i }));
    fireEvent.click(screen.getByRole("button", { name: /^submit$/i }));

    expect(
      await screen.findByText(/Support contact service is not configured/i),
    ).toBeTruthy();
  });
});
