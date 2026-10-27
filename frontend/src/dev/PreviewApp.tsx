import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import type {
  AccuracyReportV1,
  ActiveNetworkV1,
  CapabilitiesV1,
  DeviceV1,
  HealthV1,
  LocationEstimateV1,
  ZoneV1,
} from "../api/types";
import { AppShell, type PageId } from "../components/AppShell";
import { NetworkBanner } from "../components/NetworkBanner";
import { AccuracyPage } from "../features/accuracy/AccuracyPage";
import type { ApiResource } from "../hooks/useApiResource";
import { DevicesPage } from "../features/devices/DevicesPage";
import { GuidePage } from "../features/guide/GuidePage";
import { HistoryPage } from "../features/history/HistoryPage";
import { OverviewPage } from "../features/overview/OverviewPage";
import { RangePage } from "../features/range/RangePage";
import { NetworkMapPage } from "../features/network/NetworkMapPage";
import { SourcePage } from "../features/source/SourcePage";
import { pageVariants, staticVariants } from "../motion/tokens";
import { useStaticMotion } from "../motion/useStaticMotion";

/**
 * Development-only visual harness.
 *
 * The whole dashboard lives behind a login, which makes reviewing its layout
 * impossible without credentials. This renders the same shell and pages against
 * fixed data so every screen can be inspected and compared. It is mounted only
 * when `import.meta.env.DEV` is true, so it never reaches a production build.
 */

const now = new Date();
const iso = (secondsAgo: number) =>
  new Date(now.getTime() - secondsAgo * 1000).toISOString();

function ready<T>(data: T): ApiResource<T> {
  return { data, error: null, loading: false, reload: () => {}, lastRefreshedAt: now.getTime() };
}

const devices: DeviceV1[] = [
  {
    schema_version: "1.0", id: "d1", mac: "02:00:00:00:00:01",
    reported_name: "Archer BE550", first_seen_at: iso(90000), last_seen_at: iso(12),
    last_ip: "192.168.1.1", last_band: "5_ghz", active: true,
    last_link_rate_mbps: 780, last_rx_rate_mbps: 780, last_tx_rate_mbps: 780,
  },
  {
    schema_version: "1.0", id: "d2", mac: "76:e8:d5:13:3f:a9",
    reported_name: "Telefon", first_seen_at: iso(40000), last_seen_at: iso(30),
    last_ip: "192.168.1.21", last_band: null, active: true,
    last_link_rate_mbps: null, last_rx_rate_mbps: null, last_tx_rate_mbps: null,
  },
  {
    schema_version: "1.0", id: "d3", mac: "8e:35:50:f2:36:49",
    reported_name: null, first_seen_at: iso(20000), last_seen_at: iso(45),
    last_ip: "192.168.1.111", last_band: null, active: true,
    last_link_rate_mbps: null, last_rx_rate_mbps: null, last_tx_rate_mbps: null,
  },
  {
    schema_version: "1.0", id: "d4", mac: "e4:54:e8:d1:9c:9e",
    reported_name: "Notebook", first_seen_at: iso(70000), last_seen_at: iso(400),
    last_ip: "192.168.1.218", last_band: "5_ghz", active: false,
    last_link_rate_mbps: 480, last_rx_rate_mbps: 430, last_tx_rate_mbps: 410,
  },
];

const zones: ZoneV1[] = [
  { schema_version: "1.0", id: "z1", name: "Pracovna", x: 0, y: 0, width: .5, height: 1, created_at: iso(9000) },
  { schema_version: "1.0", id: "z2", name: "Ložnice", x: .5, y: 0, width: .5, height: 1, created_at: iso(8000) },
];

// Deliberately mixed: located, low confidence, thin calibration, and one with
// no proximity at all - the states most likely to look wrong.
const locations: LocationEstimateV1[] = [
  {
    schema_version: "1.0", device_id: "d1", state: "located", confidence: .93,
    zone: { id: "z1", name: "Pracovna" },
    alternatives: [{ zone: { id: "z2", name: "Ložnice" }, score: .31 }],
    method: "link_fingerprint_v1", reason_codes: [], last_seen_at: iso(12),
    proximity: 96, proximity_basis: "link_rate+rtt",
  },
  {
    schema_version: "1.0", device_id: "d2", state: "located", confidence: .58,
    zone: { id: "z2", name: "Ložnice" },
    alternatives: [{ zone: { id: "z1", name: "Pracovna" }, score: .44 }],
    method: "link_fingerprint_v1",
    reason_codes: ["LOW_CONFIDENCE", "THIN_CALIBRATION"], last_seen_at: iso(30),
    proximity: 47, proximity_basis: "rtt",
  },
  {
    schema_version: "1.0", device_id: "d3", state: "unknown", confidence: null,
    zone: null, alternatives: [], method: null,
    reason_codes: ["MODEL_NOT_READY"], last_seen_at: iso(45),
    proximity: 18, proximity_basis: "rtt",
  },
  {
    schema_version: "1.0", device_id: "d4", state: "stale", confidence: null,
    zone: null, alternatives: [], method: null,
    reason_codes: ["DEVICE_OFFLINE"], last_seen_at: iso(400),
    proximity: null, proximity_basis: null,
  },
];

const health: HealthV1 = { schema_version: "1.0", status: "ok", timestamp: iso(0) };

const capabilities: CapabilitiesV1 = {
  schema_version: "1.0", source_kind: "router_ui_visible",
  observed_fields: ["mac", "band", "tx_rate_mbps", "rx_rate_mbps", "rtt_ms"],
  rssi_available: false, localization_method: "link_fingerprint_v1",
  localization_features: ["band", "tx_rate_mbps", "rx_rate_mbps", "rtt_ms"],
  excluded_localization_fields: ["ip"], requires_calibration: true,
  minimum_zones: 2, minimum_samples_per_zone: 4, calibration_window_seconds: 30,
};

const accuracy: AccuracyReportV1 = {
  schema_version: "1.0", method: "leave_one_session_out",
  devices: [
    {
      device_id: "d1", status: "evaluated", reason: null, tested: 8, correct: 7, accuracy: 0.875,
      zones: [
        { zone: { id: "z1", name: "Pracovna" }, tested: 4, correct: 4, accuracy: 1 },
        { zone: { id: "z2", name: "Ložnice" }, tested: 4, correct: 3, accuracy: 0.75 },
      ],
      confusion: [
        { actual_zone_id: "z1", predicted_zone_id: "z1", count: 4 },
        { actual_zone_id: "z2", predicted_zone_id: "z2", count: 3 },
        { actual_zone_id: "z2", predicted_zone_id: "z1", count: 1 },
      ],
    },
    { device_id: "d2", status: "insufficient_data", reason: "x", tested: 0, correct: 0, accuracy: null, zones: [], confusion: [] },
  ],
};

// ?net=untrusted / ?net=unknown shows the other banner states.
const netParam = new URLSearchParams(window.location.search).get("net");
const activeNetwork: ActiveNetworkV1 = {
  schema_version: "1.0",
  legacy_available: netParam === "untrusted",
  network: netParam === "unknown" ? null : {
    schema_version: "1.0", id: "n1", name: netParam === "untrusted" ? "Síť 10.90.0.1" : "Doma",
    gateway_mac: "5c:8a:38:b3:46:a6", gateway_ip: "10.90.0.1",
    trusted: netParam !== "untrusted",
    scope: new URLSearchParams(window.location.search).get("scope") === "own_device" ? "own_device" : "lan", first_seen_at: iso(1000), last_seen_at: iso(1),
  },
};

export function PreviewApp() {
  const [activePage, setActivePage] = useState<PageId>("overview");
  const reduced = useStaticMotion();

  return (
    <AppShell
      activePage={activePage}
      banner={
        <NetworkBanner active={ready(activeNetwork)} canManage csrfToken="preview" onChanged={() => {}} />
      }
      loggingOut={false}
      onLogout={() => {}}
      onNavigate={setActivePage}
      user={{
        id: "u1", username: "tomas", display_name: "Tomáš",
        role: "admin", created_at: iso(100000),
      }}
    >
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={activePage}
          variants={reduced ? staticVariants : pageVariants}
          initial="hidden"
          animate="visible"
          exit="exit"
        >
          {activePage === "overview" && (
            <OverviewPage
              devices={ready(devices)}
              locations={ready(locations)}
              zones={ready(zones)}
              onStartCalibration={() => setActivePage("zones")}
            />
          )}
          {activePage === "devices" && (
            <DevicesPage devices={ready(devices)} onOpenSource={() => setActivePage("source")} />
          )}
          {activePage === "map" && (
            <NetworkMapPage
              devices={ready(devices)}
              locations={ready(locations)}
              zones={ready(zones)}
              activeNetwork={ready(activeNetwork)}
            />
          )}
          {activePage === "range" && (
            <RangePage
              devices={ready(devices)}
              locations={ready(locations)}
              onStartCalibration={() => setActivePage("zones")}
            />
          )}
          {activePage === "history" && <HistoryPage devices={ready(devices)} />}
          {activePage === "accuracy" && <AccuracyPage accuracy={ready(accuracy)} devices={ready(devices)} />}
          {activePage === "source" && (
            <SourcePage capabilities={ready(capabilities)} health={ready(health)} />
          )}
          {activePage === "guide" && (
            <GuidePage role="admin" onNavigate={setActivePage} />
          )}
          {activePage === "zones" && (
            <div className="page">
              <p className="form-intro">
                Zóny a Admin vyžadují zápis na server, takže je náhled nezobrazuje.
              </p>
            </div>
          )}
          {activePage === "admin" && (
            <div className="page">
              <p className="form-intro">
                Zóny a Admin vyžadují zápis na server, takže je náhled nezobrazuje.
              </p>
            </div>
          )}
        </motion.div>
      </AnimatePresence>
    </AppShell>
  );
}
