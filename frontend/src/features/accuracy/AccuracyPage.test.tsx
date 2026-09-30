import { render, screen, within } from "@testing-library/react";
import { AccuracyPage } from "./AccuracyPage";
import type { AccuracyReportV1, DeviceV1 } from "../../api/types";
import { readyResource } from "../../test/fixtures";

const device = {
  id: "d1",
  mac: "aa:bb:cc:dd:ee:ff",
  reported_name: "Telefon",
} as DeviceV1;

const report: AccuracyReportV1 = {
  schema_version: "1.0",
  method: "leave_one_session_out",
  devices: [
    {
      device_id: "d1",
      status: "evaluated",
      reason: null,
      tested: 4,
      correct: 3,
      accuracy: 0.75,
      zones: [
        { zone: { id: "z1", name: "Pracovna" }, tested: 2, correct: 2, accuracy: 1 },
        { zone: { id: "z2", name: "Ložnice" }, tested: 2, correct: 1, accuracy: 0.5 },
      ],
      confusion: [
        { actual_zone_id: "z1", predicted_zone_id: "z1", count: 2 },
        { actual_zone_id: "z2", predicted_zone_id: "z2", count: 1 },
        { actual_zone_id: "z2", predicted_zone_id: null, count: 1 },
      ],
    },
  ],
};

test("ukáže celkovou přesnost, úspěšnost pokojů i nenalezené odhady", () => {
  render(<AccuracyPage accuracy={readyResource(report)} devices={readyResource([device])} />);

  expect(screen.getByText("Telefon")).toBeInTheDocument();
  expect(screen.getByText("75 %")).toBeInTheDocument();
  expect(screen.getByText("3 z 4 ověřovacích měření určeno správně")).toBeInTheDocument();
  const table = screen.getByRole("table");
  expect(within(table).getByRole("columnheader", { name: "Nenalezeno" })).toBeInTheDocument();
  const lozniceRow = within(table).getByRole("rowheader", { name: "Ložnice" }).closest("tr")!;
  expect(within(lozniceRow).getByText("50 %")).toBeInTheDocument();
});

test("bez dostatku měření nevymýšlí čísla", () => {
  const thin: AccuracyReportV1 = {
    ...report,
    devices: [{ ...report.devices[0]!, status: "insufficient_data", accuracy: null, zones: [], confusion: [] }],
  };

  render(<AccuracyPage accuracy={readyResource(thin)} devices={readyResource([device])} />);

  expect(screen.getByText(/zatím nejde změřit/)).toBeInTheDocument();
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
  expect(screen.queryByText(/ %/)).not.toBeInTheDocument();
});

test("bez zařízení s kalibrací vysvětlí, co udělat", () => {
  render(<AccuracyPage accuracy={readyResource({ ...report, devices: [] })} devices={readyResource([device])} />);

  expect(screen.getByText("Zatím není co ověřovat")).toBeInTheDocument();
});
