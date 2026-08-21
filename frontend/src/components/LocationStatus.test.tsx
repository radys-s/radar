import { render, screen } from "@testing-library/react";
import { LocationStatus } from "./LocationStatus";
import type { LocationEstimateV1 } from "../api/types";

test("vysvětlí nedostupnost lokalizace bez RSSI", () => {
  const estimate: LocationEstimateV1 = {
    schema_version: "1.0",
    device_id: "f5ca662a-6c88-46bb-9d67-5142632a0839",
    state: "unknown",
    confidence: null,
    zone: null,
    alternatives: [],
    method: null,
    reason_codes: ["RSSI_UNAVAILABLE"],
    last_seen_at: "2026-08-10T18:00:00Z",
    proximity: null,
    proximity_basis: null,
  };

  render(<LocationStatus estimate={estimate} />);

  expect(screen.getByText("RSSI není dostupné")).toBeInTheDocument();
  expect(
    screen.getByText(
      "Hrubý odhad zóny může po kalibraci využít pásmo a linkové rychlosti.",
    ),
  ).toBeInTheDocument();
  expect(screen.queryByText(/metr/i)).not.toBeInTheDocument();
});

test("zobrazí hrubý odhad, alternativu a varování při nízké jistotě", () => {
  const estimate: LocationEstimateV1 = {
    schema_version: "1.0",
    device_id: "f5ca662a-6c88-46bb-9d67-5142632a0839",
    state: "located",
    confidence: 0.58,
    zone: { id: "9f0df84f-df1b-41ef-988e-72eed0c93025", name: "Pracovna" },
    alternatives: [
      {
        zone: { id: "0808a968-d3b1-445b-977e-8df53ae749dc", name: "Kuchyň" },
        score: 0.41,
      },
    ],
    method: "link_fingerprint_v1",
    reason_codes: ["LOW_CONFIDENCE"],
    last_seen_at: "2026-08-10T18:00:00Z",
    proximity: null,
    proximity_basis: null,
  };

  render(<LocationStatus estimate={estimate} />);

  expect(screen.getByText("Hrubý odhad zóny: Pracovna")).toBeInTheDocument();
  expect(screen.getByText("Jistota 58 %")).toBeInTheDocument();
  expect(screen.getByText("Alternativa: Kuchyň (41 %)")).toBeInTheDocument();
  expect(screen.getByText(/nízká jistota/i)).toBeInTheDocument();
});

test("nabídne kalibraci, pokud model není připravený", async () => {
  const onStartCalibration = vi.fn();
  const estimate: LocationEstimateV1 = {
    schema_version: "1.0",
    device_id: "f5ca662a-6c88-46bb-9d67-5142632a0839",
    state: "unknown",
    confidence: null,
    zone: null,
    alternatives: [],
    method: null,
    reason_codes: ["MODEL_NOT_READY"],
    last_seen_at: "2026-08-10T18:00:00Z",
    proximity: null,
    proximity_basis: null,
  };

  render(
    <LocationStatus
      estimate={estimate}
      onStartCalibration={onStartCalibration}
    />,
  );

  screen.getByRole("button", { name: "Spustit kalibraci" }).click();
  expect(onStartCalibration).toHaveBeenCalledOnce();
});
