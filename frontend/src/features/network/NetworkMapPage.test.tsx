import { fireEvent, render, screen } from "@testing-library/react";
import { NetworkMapPage } from "./NetworkMapPage";
import { layoutNetwork } from "./networkLayout";
import type { ActiveNetworkV1, DeviceV1, LocationEstimateV1, ZoneV1 } from "../../api/types";
import { readyResource } from "../../test/fixtures";

const device = (id: string, name: string) =>
  ({
    id,
    mac: `aa:00:00:00:00:0${id}`,
    reported_name: name,
    last_ip: "192.168.1.5",
    last_seen_at: new Date().toISOString(),
    active: true,
  }) as DeviceV1;
const zone = (id: string, name: string) => ({ id, name }) as ZoneV1;
const estimate = (deviceId: string, zoneId: string | null, proximity: number | null) =>
  ({
    device_id: deviceId,
    state: zoneId ? "located" : "unknown",
    zone: zoneId ? { id: zoneId, name: zoneId } : null,
    proximity,
  }) as LocationEstimateV1;
const network = (scope: "lan" | "own_device") =>
  ({ network: { scope }, legacy_available: false }) as ActiveNetworkV1;

test("silnější spojení je blíž středu a neznámé zařízení leží na okraji", () => {
  const { nodes } = layoutNetwork(
    [device("1", "A"), device("2", "B"), device("3", "C")],
    [estimate("1", "z1", 90), estimate("2", "z1", 20), estimate("3", null, null)],
    [zone("z1", "Pracovna")],
  );
  const dist = (id: string) => {
    const node = nodes.find((n) => n.device.id === id)!;
    return Math.hypot(node.x - 50, node.y - 50);
  };
  expect(dist("1")).toBeLessThan(dist("2"));
  expect(dist("2")).toBeLessThan(dist("3"));
});

test("zobrazí zóny, zařízení a detail po výběru", () => {
  render(
    <NetworkMapPage
      devices={readyResource([device("1", "Telefon")])}
      locations={readyResource([estimate("1", "z1", 70)])}
      zones={readyResource([zone("z1", "Pracovna")])}
      activeNetwork={readyResource(network("lan"))}
    />,
  );
  expect(screen.getByText("Pracovna")).toBeInTheDocument();
  expect(screen.queryByRole("note")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Telefon/ }));
  expect(screen.getByText("70 / 100")).toBeInTheDocument();
});

test("na cizí síti upozorní, že se lokalizuje jen tento počítač", () => {
  render(
    <NetworkMapPage
      devices={readyResource([])}
      locations={readyResource([])}
      zones={readyResource([])}
      activeNetwork={readyResource(network("own_device"))}
    />,
  );
  expect(screen.getByRole("note")).toHaveTextContent("jen vlastní Wi-Fi kartu");
});
