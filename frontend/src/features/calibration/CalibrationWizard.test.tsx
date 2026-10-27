import userEvent from "@testing-library/user-event";
import { render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { api } from "../../api/client";
import type { CalibrationSessionV1, DeviceV1, ZoneV1 } from "../../api/types";
import { CalibrationWizard } from "./CalibrationWizard";

const now = new Date().toISOString();
const device = {
  schema_version: "1.0",
  id: "d1",
  mac: "aa:bb:cc:dd:ee:01",
  reported_name: "Telefon",
  first_seen_at: now,
  last_seen_at: now,
  active: true,
} as unknown as DeviceV1;
const zones = ["z1", "z2"].map((id) => ({
  schema_version: "1.0",
  id,
  name: `Zóna ${id}`,
  x: 0,
  y: 0,
  width: 1,
  height: 1,
  created_at: now,
})) as unknown as ZoneV1[];

test("„Jsem tady“ uloží poslední měření jako dokončenou zónu", async () => {
  vi.spyOn(api, "getCalibrationSessions").mockResolvedValue([]);
  const confirm = vi.spyOn(api, "confirmCalibration").mockResolvedValue({
    id: "s1",
    device_id: "d1",
    zone_id: "z1",
    status: "completed",
    sample_count: 5,
    usable_sample_count: 5,
  } as unknown as CalibrationSessionV1);
  const changed = vi.fn();

  render(
    <CalibrationWizard
      canManage
      csrfToken="csrf"
      devices={[device]}
      zones={zones}
      onCalibrationChanged={changed}
    />,
  );

  await userEvent.click(await screen.findByRole("button", { name: "Jsem tady" }));

  await waitFor(() => expect(confirm).toHaveBeenCalledWith("d1", "z1", "csrf"));
  expect(await screen.findByText("Uloženo 5 použitelných vzorků")).toBeInTheDocument();
  expect(changed).toHaveBeenCalled();
});
