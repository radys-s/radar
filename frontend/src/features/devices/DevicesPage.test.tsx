import { render, screen } from "@testing-library/react";
import { DevicesPage } from "./DevicesPage";
import { readyResource } from "../../test/fixtures";
import type { DeviceV1 } from "../../api/types";

test("zobrazí prázdný stav bez zařízení", () => {
  render(<DevicesPage devices={readyResource([])} />);
  expect(screen.getByText("Zatím žádná zařízení")).toBeInTheDocument();
});

test("zobrazí zařízení a normalizuje MAC adresu", () => {
  const device: DeviceV1 = {
    schema_version: "1.0",
    id: "652f93da-1fed-476e-b1fa-88820b23f126",
    mac: "aabb.ccdd.eeff",
    reported_name: "Lenovo notebook",
    first_seen_at: new Date().toISOString(),
    last_ip: "192.168.0.42",
    last_band: "5_ghz",
    last_link_rate_mbps: 866,
    last_rx_rate_mbps: 721,
    last_tx_rate_mbps: 640,
    active: true,
    last_seen_at: new Date().toISOString(),
  };

  render(<DevicesPage devices={readyResource([device])} />);

  expect(screen.getByText("Lenovo notebook")).toBeInTheDocument();
  expect(screen.getByText("AA:BB:CC:DD:EE:FF")).toBeInTheDocument();
  expect(screen.getByText("192.168.0.42")).toBeInTheDocument();
  expect(screen.getByText("5 GHz")).toBeInTheDocument();
  expect(screen.getByText("866 Mb/s")).toBeInTheDocument();
  expect(screen.getByText("Aktivní")).toBeInTheDocument();
});
