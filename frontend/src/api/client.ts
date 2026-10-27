import type {
  AccessRequestAdminV1,
  AccuracyReportV1,
  ActiveNetworkV1,
  AccessRequestReceiptV1,
  AccessRequestStatusV1,
  AuthSessionV1,
  BootstrapStatusV1,
  CapabilitiesV1,
  CalibrationSessionV1,
  CollectionV1,
  CreateZoneV1,
  DeviceHistoryV1,
  DeviceV1,
  HealthV1,
  LocationEstimateV1,
  NetworkV1,
  UUID,
  ZoneV1,
} from "./types";

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000/api/v1";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? DEFAULT_API_BASE_URL
).replace(/\/$/, "");

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");

  if (init.body) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    credentials: "include",
    headers,
  });

  if (!response.ok) {
    let message = `API vrátilo chybu ${response.status}.`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) message = body.detail;
    } catch {
      // Odpověď nemusí obsahovat JSON; stavový kód zůstává zdrojem pravdy.
    }
    throw new ApiError(response.status, message);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function unwrapCollection<T>(response: CollectionV1<T> | T[]): T[] {
  return Array.isArray(response) ? response : response.items;
}

export const api = {
  getBootstrapStatus: (signal?: AbortSignal) =>
    apiFetch<BootstrapStatusV1>("/auth/bootstrap/status", { signal }),

  bootstrapAdmin: (displayName: string, username: string, password: string) =>
    apiFetch<AuthSessionV1>("/auth/bootstrap", {
      method: "POST",
      body: JSON.stringify({
        display_name: displayName,
        username,
        password,
      }),
    }),

  getCurrentUser: (signal?: AbortSignal) =>
    apiFetch<AuthSessionV1>("/auth/me", { signal }),

  login: (username: string, password: string) =>
    apiFetch<AuthSessionV1>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),

  logout: (csrfToken: string) =>
    apiFetch<void>("/auth/logout", {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
    }),

  createAccessRequest: (name: string, reason: string) =>
    apiFetch<AccessRequestReceiptV1>("/access-requests", {
      method: "POST",
      body: JSON.stringify({ name, reason }),
    }),

  getAccessRequestStatus: (statusCode: string, signal?: AbortSignal) =>
    apiFetch<AccessRequestStatusV1>(
      `/access-requests/status/${encodeURIComponent(statusCode)}`,
      { signal },
    ),

  acceptInvite: (token: string, username: string, password: string) =>
    apiFetch<AuthSessionV1>("/auth/invites/accept", {
      method: "POST",
      body: JSON.stringify({ token, username, password }),
    }),

  getAccessRequests: async (statusFilter = "pending", signal?: AbortSignal) =>
    unwrapCollection(
      await apiFetch<CollectionV1<AccessRequestAdminV1>>(
        `/admin/access-requests?status_filter=${encodeURIComponent(statusFilter)}`,
        { signal },
      ),
    ),

  approveAccessRequest: (requestId: UUID, csrfToken: string) =>
    apiFetch<{ schema_version: "1.0"; request: AccessRequestAdminV1 }>(
      `/admin/access-requests/${encodeURIComponent(requestId)}/approve`,
      { method: "POST", headers: { "X-CSRF-Token": csrfToken } },
    ),

  rejectAccessRequest: (requestId: UUID, csrfToken: string) =>
    apiFetch<{ schema_version: "1.0"; request: AccessRequestAdminV1 }>(
      `/admin/access-requests/${encodeURIComponent(requestId)}/reject`,
      { method: "POST", headers: { "X-CSRF-Token": csrfToken } },
    ),

  getHealth: (signal?: AbortSignal) =>
    apiFetch<HealthV1>("/health", { signal }),

  getCapabilities: (signal?: AbortSignal) =>
    apiFetch<CapabilitiesV1>("/capabilities", { signal }),

  getDevices: async (signal?: AbortSignal) =>
    unwrapCollection(
      await apiFetch<CollectionV1<DeviceV1> | DeviceV1[]>("/devices", {
        signal,
      }),
    ),

  getDeviceHistory: async (deviceId: UUID, signal?: AbortSignal) => {
    const response = await apiFetch<DeviceHistoryV1>(
      `/devices/${encodeURIComponent(deviceId)}/history`,
      { signal },
    );
    return response.observations;
  },

  getZones: async (signal?: AbortSignal) =>
    unwrapCollection(
      await apiFetch<CollectionV1<ZoneV1> | ZoneV1[]>("/zones", {
        signal,
      }),
    ),

  createZone: (input: CreateZoneV1, csrfToken: string) =>
    apiFetch<ZoneV1>("/zones", {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
      body: JSON.stringify(input),
    }),

  mergeDevice: (sourceId: UUID, targetId: UUID, csrfToken: string) =>
    apiFetch<DeviceV1>(`/devices/${encodeURIComponent(sourceId)}/merge`, {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
      body: JSON.stringify({ target_id: targetId }),
    }),

  getCalibrationSessions: async (signal?: AbortSignal) =>
    unwrapCollection(
      await apiFetch<
        CollectionV1<CalibrationSessionV1> | CalibrationSessionV1[]
      >("/calibrations/sessions", { signal }),
    ),

  startCalibration: (deviceId: UUID, zoneId: UUID, csrfToken: string) =>
    apiFetch<CalibrationSessionV1>("/calibrations/sessions", {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
      body: JSON.stringify({
        schema_version: "1.0",
        device_id: deviceId,
        zone_id: zoneId,
      }),
    }),

  confirmCalibration: (deviceId: UUID, zoneId: UUID, csrfToken: string) =>
    apiFetch<CalibrationSessionV1>("/calibrations/confirm", {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
      body: JSON.stringify({
        schema_version: "1.0",
        device_id: deviceId,
        zone_id: zoneId,
      }),
    }),

  stopCalibration: (sessionId: UUID, csrfToken: string) =>
    apiFetch<CalibrationSessionV1>(
      `/calibrations/sessions/${encodeURIComponent(sessionId)}/stop`,
      { method: "POST", headers: { "X-CSRF-Token": csrfToken } },
    ),

  getActiveNetwork: (signal?: AbortSignal) =>
    apiFetch<ActiveNetworkV1>("/networks/active", { signal }),

  trustNetwork: (
    networkId: UUID,
    adoptLegacy: boolean,
    csrfToken: string,
    scope: "lan" | "own_device" = "lan",
  ) =>
    apiFetch<NetworkV1>(`/networks/${encodeURIComponent(networkId)}/trust`, {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
      body: JSON.stringify({ schema_version: "1.0", adopt_legacy: adoptLegacy, scope }),
    }),

  getAccuracy: (signal?: AbortSignal) =>
    apiFetch<AccuracyReportV1>("/accuracy", { signal }),

  getLocations: async (signal?: AbortSignal) =>
    unwrapCollection(
      await apiFetch<
        CollectionV1<LocationEstimateV1> | LocationEstimateV1[]
      >("/locations", { signal }),
    ),
};
