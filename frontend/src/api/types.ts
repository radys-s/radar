export type ISODateTime = string;
export type UUID = string;
export type SchemaVersionV1 = "1.0";

export interface HealthV1 {
  schema_version: SchemaVersionV1;
  status: "ok";
  timestamp: ISODateTime;
}

export interface CapabilitiesV1 {
  schema_version: SchemaVersionV1;
  source_kind: "router_ui_visible";
  observed_fields: string[];
  rssi_available: false;
  localization_method: "link_fingerprint_v1";
  localization_features: string[];
  excluded_localization_fields: string[];
  requires_calibration: true;
  minimum_zones: 2;
  minimum_samples_per_zone: 4;
  calibration_window_seconds: 30;
}

export interface DeviceV1 {
  schema_version: SchemaVersionV1;
  id: UUID;
  mac: string;
  reported_name: string | null;
  first_seen_at: ISODateTime;
  last_seen_at: ISODateTime;
  last_ip: string | null;
  last_band: string | null;
  active: boolean | null;
  last_link_rate_mbps: number | null;
  last_rx_rate_mbps: number | null;
  last_tx_rate_mbps: number | null;
}

export interface ZoneRectangleV1 {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface ZoneV1 {
  schema_version: SchemaVersionV1;
  id: UUID;
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
  created_at: ISODateTime;
}

export interface CreateZoneV1 {
  schema_version: SchemaVersionV1;
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

export type LocationStateV1 = "located" | "unknown" | "stale";

export interface LocationZoneV1 {
  id: UUID;
  name: string;
}

export interface LocationAlternativeV1 {
  zone: LocationZoneV1;
  score: number;
}

export interface LocationEstimateV1 {
  schema_version: SchemaVersionV1;
  device_id: UUID;
  state: LocationStateV1;
  confidence: number | null;
  zone: LocationZoneV1 | null;
  alternatives: LocationAlternativeV1[];
  method: "link_fingerprint_v1" | null;
  reason_codes: string[];
  last_seen_at: ISODateTime;
  /** 0-100 relative to this device's own history. Never metres. */
  proximity: number | null;
  proximity_basis: "link_rate" | "rtt" | "link_rate+rtt" | null;
}

export interface DeviceHistoryItemV1 {
  schema_version: SchemaVersionV1;
  id: UUID;
  captured_at: ISODateTime;
  ip: string | null;
  reported_name: string | null;
  band: string | null;
  link_rate_mbps: number | null;
  rx_rate_mbps: number | null;
  tx_rate_mbps: number | null;
  connected_seconds: number | null;
  active: boolean | null;
}

export interface DeviceHistoryV1 {
  schema_version: SchemaVersionV1;
  device_id: UUID;
  observations: DeviceHistoryItemV1[];
}

export interface StartCalibrationV1 {
  schema_version: SchemaVersionV1;
  device_id: UUID;
  zone_id: UUID;
}

export interface CalibrationSessionV1 {
  schema_version: SchemaVersionV1;
  id: UUID;
  device_id: UUID;
  zone_id: UUID;
  status: "active" | "completed" | "cancelled";
  started_at: ISODateTime;
  stopped_at: ISODateTime | null;
  sample_count: number;
  usable_sample_count: number;
}

export interface CollectionV1<T> {
  schema_version: SchemaVersionV1;
  items: T[];
}

export type UserRoleV1 = "admin" | "viewer";

export interface AuthUserV1 {
  id: UUID;
  username: string;
  display_name: string;
  role: UserRoleV1;
  created_at: ISODateTime;
}

export interface AuthSessionV1 {
  schema_version: SchemaVersionV1;
  user: AuthUserV1;
  csrf_token: string;
}

export interface BootstrapStatusV1 {
  schema_version: SchemaVersionV1;
  bootstrap_required: boolean;
}

export type AccessStatusV1 = "pending" | "approved" | "rejected" | "claimed";

export interface AccessRequestAdminV1 {
  id: UUID;
  name: string;
  reason: string;
  status: AccessStatusV1;
  created_at: ISODateTime;
  decided_at: ISODateTime | null;
  claimed_at: ISODateTime | null;
}

export interface AccessRequestReceiptV1 {
  schema_version: SchemaVersionV1;
  request_id: UUID;
  status: "pending";
  status_code: string;
  status_path: string;
  created_at: ISODateTime;
}

export interface AccessRequestStatusV1 {
  schema_version: SchemaVersionV1;
  request_id: UUID;
  name: string;
  status: AccessStatusV1;
  created_at: ISODateTime;
  decided_at: ISODateTime | null;
  invite_token: string | null;
  invite_expires_at: ISODateTime | null;
}

export interface NetworkV1 {
  schema_version: SchemaVersionV1;
  id: UUID;
  name: string;
  gateway_mac: string | null;
  gateway_ip: string | null;
  trusted: boolean;
  /** lan: měří se sousední zařízení; own_device: jen vlastní Wi-Fi karta tohoto počítače. */
  scope: "lan" | "own_device";
  first_seen_at: ISODateTime;
  last_seen_at: ISODateTime;
}

export interface ActiveNetworkV1 {
  schema_version: SchemaVersionV1;
  /** null: síť počítače se nepodařilo rozpoznat. */
  network: NetworkV1 | null;
  /** true, dokud existují data z doby před sítěmi, která lze přiřadit této síti. */
  legacy_available: boolean;
}

export interface ZoneAccuracyV1 {
  zone: LocationZoneV1;
  tested: number;
  correct: number;
  accuracy: number | null;
}

export interface ConfusionCellV1 {
  actual_zone_id: UUID;
  predicted_zone_id: UUID | null;
  count: number;
}

export interface DeviceAccuracyV1 {
  device_id: UUID;
  status: "evaluated" | "insufficient_data";
  reason: string | null;
  tested: number;
  correct: number;
  accuracy: number | null;
  zones: ZoneAccuracyV1[];
  confusion: ConfusionCellV1[];
}

export interface AccuracyReportV1 {
  schema_version: SchemaVersionV1;
  method: "leave_one_session_out";
  devices: DeviceAccuracyV1[];
}
