import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NetworkBanner } from "./NetworkBanner";
import { api } from "../api/client";
import type { ActiveNetworkV1, NetworkV1 } from "../api/types";
import { readyResource } from "../test/fixtures";

const network: NetworkV1 = {
  schema_version: "1.0",
  id: "n1",
  name: "Síť 10.90.0.1",
  gateway_mac: "5c:8a:38:b3:46:a6",
  gateway_ip: "10.90.0.1",
  trusted: false,
  scope: "lan",
  first_seen_at: "2026-09-30T10:00:00Z",
  last_seen_at: "2026-09-30T10:00:00Z",
};

function active(overrides: Partial<ActiveNetworkV1> = {}): ActiveNetworkV1 {
  return { schema_version: "1.0", network, legacy_available: false, ...overrides };
}

function renderBanner(data: ActiveNetworkV1, canManage = true, onChanged = vi.fn()) {
  render(
    <NetworkBanner active={readyResource(data)} canManage={canManage} csrfToken="csrf" onChanged={onChanged} />,
  );
  return onChanged;
}

afterEach(() => vi.restoreAllMocks());

test("nepotvrzená síť ukáže výzvu a jen jedno tlačítko, když není co převzít", () => {
  renderBanner(active());

  expect(screen.getByRole("alert")).toHaveTextContent("Cizí sítě Radar nesonduje");
  expect(screen.getByRole("button", { name: "Tohle je nová síť" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /dosud měřil/ })).not.toBeInTheDocument();
});

test("starší data nabídnou převzetí a pošlou adopt_legacy", async () => {
  const trust = vi.spyOn(api, "trustNetwork").mockResolvedValue({ ...network, trusted: true });
  const onChanged = renderBanner(active({ legacy_available: true }));

  await userEvent.click(screen.getByRole("button", { name: "Tohle je síť, na které jsem dosud měřil" }));

  await waitFor(() => expect(onChanged).toHaveBeenCalled());
  expect(trust).toHaveBeenCalledWith("n1", true, "csrf", "lan");
});

test("cizí síť lze potvrdit jako vlastní zařízení bez převzetí dat", async () => {
  const trust = vi.spyOn(api, "trustNetwork").mockResolvedValue({ ...network, trusted: true, scope: "own_device" });
  renderBanner(active({ legacy_available: true }));

  await userEvent.click(screen.getByRole("button", { name: /Moje zařízení na cizí síti/ }));

  await waitFor(() => expect(trust).toHaveBeenCalledWith("n1", false, "csrf", "own_device"));
});

test("nová síť se potvrdí bez převzetí starých dat", async () => {
  const trust = vi.spyOn(api, "trustNetwork").mockResolvedValue({ ...network, trusted: true });
  renderBanner(active({ legacy_available: true }));

  await userEvent.click(screen.getByRole("button", { name: "Tohle je nová síť" }));

  await waitFor(() => expect(trust).toHaveBeenCalledWith("n1", false, "csrf", "lan"));
});

test("chybu potvrzení ukáže a nepřenačítá data", async () => {
  vi.spyOn(api, "trustNetwork").mockRejectedValue(new Error("Síť už je potvrzená jinde."));
  const onChanged = renderBanner(active());

  await userEvent.click(screen.getByRole("button", { name: "Tohle je nová síť" }));

  expect(await screen.findByText("Síť už je potvrzená jinde.")).toBeInTheDocument();
  expect(onChanged).not.toHaveBeenCalled();
});

test("uživatel bez práv potvrzovat nemůže", () => {
  renderBanner(active(), false);

  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  expect(screen.getByText("Potvrdit síť může jen správce.")).toBeInTheDocument();
});

test("potvrzená síť je jen nenápadný štítek", () => {
  renderBanner(active({ network: { ...network, trusted: true, name: "Doma" } }));

  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(screen.getByText("Doma")).toBeInTheDocument();
});

test("nerozpoznaná síť řekne, že se nic neměří", () => {
  renderBanner(active({ network: null }));

  expect(screen.getByRole("status")).toHaveTextContent("Radar zatím nic neměří");
});
