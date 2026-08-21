import { render, screen, waitFor } from "@testing-library/react";
import { CountUp } from "./CountUp";
import { Reveal, RevealGroup, RevealItem } from "./Reveal";
import { RadarSweep } from "../components/RadarSweep";
import type { DeviceV1, LocationEstimateV1 } from "../api/types";
import globalCss from "../styles/global.css?raw";

/**
 * Motion must never gate content. Whatever the animation state, the text has to
 * be in the DOM and reachable - otherwise a reveal becomes an accessibility bug
 * rather than a flourish.
 */

test("revealovaný obsah je dostupný, ne skrytý za animací", () => {
  render(
    <Reveal>
      <p>Obsah panelu</p>
    </Reveal>,
  );
  expect(screen.getByText("Obsah panelu")).toBeInTheDocument();
});

test("skupina vykreslí všechny potomky", () => {
  render(
    <RevealGroup>
      <RevealItem><span>První</span></RevealItem>
      <RevealItem><span>Druhý</span></RevealItem>
      <RevealItem><span>Třetí</span></RevealItem>
    </RevealGroup>,
  );
  expect(screen.getByText("První")).toBeInTheDocument();
  expect(screen.getByText("Druhý")).toBeInTheDocument();
  expect(screen.getByText("Třetí")).toBeInTheDocument();
});

test("počítadlo skončí na cílové hodnotě", async () => {
  render(<CountUp value={42} />);
  // The settled value is exposed for assistive tech from the first frame.
  await waitFor(() => expect(screen.getByText("42")).toBeInTheDocument());
});

const device = (id: string, mac: string): DeviceV1 => ({
  schema_version: "1.0",
  id,
  mac,
  reported_name: `Zařízení ${id}`,
  first_seen_at: "2026-08-21T10:00:00Z",
  last_seen_at: "2026-08-21T10:05:00Z",
  last_ip: "192.168.1.20",
  last_band: "5_ghz",
  last_link_rate_mbps: 500,
  last_rx_rate_mbps: 450,
  last_tx_rate_mbps: 400,
  active: true,
});

const estimate = (deviceId: string, proximity: number | null): LocationEstimateV1 => ({
  schema_version: "1.0",
  device_id: deviceId,
  state: "located",
  confidence: 0.9,
  zone: { id: "z1", name: "Pracovna" },
  alternatives: [],
  method: "link_fingerprint_v1",
  reason_codes: [],
  last_seen_at: "2026-08-21T10:05:00Z",
  proximity,
  proximity_basis: proximity === null ? null : "link_rate+rtt",
});

test("radar vypíše zařízení i jeho blízkost", () => {
  render(
    <RadarSweep
      devices={[device("a", "aa:bb:cc:dd:ee:01")]}
      estimates={[estimate("a", 73)]}
    />,
  );
  expect(screen.getByText("Zařízení a")).toBeInTheDocument();
  expect(screen.getByText("73")).toBeInTheDocument();
});

test("zařízení bez naměřené blízkosti nedostane vymyšlené číslo", () => {
  render(
    <RadarSweep
      devices={[device("b", "aa:bb:cc:dd:ee:02")]}
      estimates={[estimate("b", null)]}
    />,
  );
  expect(screen.getByText("—")).toBeInTheDocument();
});

test("stejná MAC dostane vždy stejnou pozici na radaru", () => {
  const first = render(
    <RadarSweep devices={[device("c", "aa:bb:cc:dd:ee:03")]} estimates={[estimate("c", 50)]} />,
  );
  const initial = first.container.querySelector(".radar-blip")?.getAttribute("cx");
  first.unmount();

  const second = render(
    <RadarSweep devices={[device("c", "aa:bb:cc:dd:ee:03")]} estimates={[estimate("c", 50)]} />,
  );
  const repeated = second.container.querySelector(".radar-blip")?.getAttribute("cx");

  expect(initial).toBeTruthy();
  expect(repeated).toBe(initial);
});

test("bližší zařízení leží blíž středu než vzdálenější", () => {
  const near = render(
    <RadarSweep devices={[device("d", "aa:bb:cc:dd:ee:04")]} estimates={[estimate("d", 95)]} />,
  );
  const nearCx = Number(near.container.querySelector(".radar-blip")?.getAttribute("cx"));
  const nearCy = Number(near.container.querySelector(".radar-blip")?.getAttribute("cy"));
  near.unmount();

  const far = render(
    <RadarSweep devices={[device("d", "aa:bb:cc:dd:ee:04")]} estimates={[estimate("d", 5)]} />,
  );
  const farCx = Number(far.container.querySelector(".radar-blip")?.getAttribute("cx"));
  const farCy = Number(far.container.querySelector(".radar-blip")?.getAttribute("cy"));

  const centre = 130;
  const nearRadius = Math.hypot(nearCx - centre, nearCy - centre);
  const farRadius = Math.hypot(farCx - centre, farCy - centre);
  expect(nearRadius).toBeLessThan(farRadius);
});

test("prázdný radar to řekne místo aby předstíral zařízení", () => {
  render(<RadarSweep devices={[]} estimates={[]} />);
  expect(screen.getByText("Zatím žádná zařízení")).toBeInTheDocument();
});

/**
 * Two regressions worth pinning, both from the same lesson: an animation must
 * not quietly redefine the geometry or the layout around it.
 */

test("rotující část radaru se točí kolem středu viewBoxu, ne kolem sebe", () => {
  // Motion forces transform-box: fill-box on transformed SVG unless the style
  // says otherwise, which re-bases the origin onto the element's own bounding
  // box and sends the sweep orbiting a point far off the radar centre.
  const { container } = render(
    <RadarSweep
      devices={[device("e", "aa:bb:cc:dd:ee:05")]}
      estimates={[estimate("e", 60)]}
    />,
  );
  const rotor = container.querySelector(".radar-rotor") as SVGGElement | null;
  expect(rotor).not.toBeNull();
  expect(rotor!.style.transformBox).toBe("view-box");
  expect(rotor!.style.transformOrigin).toBe("130px 130px");
});

test("prstence i body radaru mají stejný referenční rámec", () => {
  const { container } = render(
    <RadarSweep
      devices={[device("f", "aa:bb:cc:dd:ee:06")]}
      estimates={[estimate("f", 40)]}
    />,
  );
  const transformed = [
    ...container.querySelectorAll<SVGElement>("[style*='transform-origin']"),
  ];
  expect(transformed.length).toBeGreaterThan(0);
  for (const element of transformed) {
    expect(element.style.transformBox).toBe("view-box");
  }
});

test("indikátor navigace zůstává mimo tok gridu", () => {
  // `.nav-item > *` would otherwise override the indicator's absolute
  // positioning by sheer source order, turning it into a grid cell that pushes
  // the item's own number onto a second row.
  expect(globalCss).toContain(".nav-item > *:not(.nav-item-indicator)");
  expect(globalCss).not.toMatch(/\.nav-item > \*\s*\{/);
});
