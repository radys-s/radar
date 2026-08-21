import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AuthPage } from "./AuthPage";

afterEach(() => vi.unstubAllGlobals());

test("při prvním spuštění nabídne vytvoření admin účtu", () => {
  render(<AuthPage bootstrapRequired onAuthenticated={vi.fn()} />);

  expect(screen.getByRole("heading", { name: "Vytvoření prvního admina" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Vytvořit admin účet" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Požádat o přístup" })).not.toBeInTheDocument();
});

test("uloží lokální žádost a zobrazí její stavový kód", async () => {
  const user = userEvent.setup();
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({
    schema_version: "1.0",
    request_id: "1b4e9590-c872-447a-930c-709f811fb84f",
    status: "pending",
    status_code: "private-status-code",
    status_path: "/api/v1/access-requests/status/private-status-code",
    created_at: "2026-08-16T12:00:00Z",
  }), { status: 201, headers: { "Content-Type": "application/json" } })));

  render(<AuthPage bootstrapRequired={false} onAuthenticated={vi.fn()} />);
  await user.click(screen.getByRole("button", { name: "Požádat o přístup" }));
  await user.type(screen.getByLabelText("Jméno"), "Eva");
  await user.type(screen.getByLabelText("Proč přístup potřebujete"), "Chci sledovat domácí zařízení.");
  await user.click(screen.getByRole("button", { name: "Odeslat žádost" }));

  expect(await screen.findByLabelText("Kód žádosti")).toHaveValue("private-status-code");
  expect(fetch).toHaveBeenCalledWith(
    expect.stringContaining("/access-requests"),
    expect.objectContaining({ credentials: "include", method: "POST" }),
  );
});
