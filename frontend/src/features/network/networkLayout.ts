import type { DeviceV1, LocationEstimateV1, ZoneV1 } from "../../api/types";

export interface MapNode {
  device: DeviceV1;
  zoneId: string | null;
  proximity: number | null;
  /** Position in a 0-100 box centred on the server. */
  x: number;
  y: number;
}

export interface MapSector {
  zoneId: string | null;
  name: string;
  startAngle: number;
  endAngle: number;
  count: number;
}

const CENTER = 50;
const INNER = 14;
const OUTER = 44;

/**
 * Lays devices out around the server.
 *
 * Angle = the zone's sector, radius = relative proximity (strong link -> close).
 * Neither is a measured coordinate: a device without a reading sits on the
 * outer rim so "unknown" never looks like "very close".
 */
export function layoutNetwork(
  devices: DeviceV1[],
  locations: LocationEstimateV1[],
  zones: ZoneV1[],
): { nodes: MapNode[]; sectors: MapSector[] } {
  const byDevice = new Map(locations.map((estimate) => [estimate.device_id, estimate]));
  const zoneIds = new Set(zones.map((zone) => zone.id));
  const groups: { zoneId: string | null; name: string; items: MapNode[] }[] = [
    ...zones.map((zone) => ({ zoneId: zone.id, name: zone.name, items: [] as MapNode[] })),
    { zoneId: null, name: "Neurčeno", items: [] as MapNode[] },
  ];
  const groupFor = (zoneId: string | null) =>
    groups.find((group) => group.zoneId === zoneId) ?? groups[groups.length - 1]!;

  for (const device of devices) {
    const estimate = byDevice.get(device.id);
    const zoneId =
      estimate?.state === "located" && estimate.zone && zoneIds.has(estimate.zone.id)
        ? estimate.zone.id
        : null;
    groupFor(zoneId).items.push({
      device,
      zoneId,
      proximity: estimate?.proximity ?? null,
      x: CENTER,
      y: CENTER,
    });
  }

  // Zones stay visible when empty; the "unknown" sector only when it has devices.
  const visible = groups.filter((group) => group.zoneId !== null || group.items.length > 0);
  const span = 360 / Math.max(visible.length, 1);
  const sectors: MapSector[] = [];
  const nodes: MapNode[] = [];

  visible.forEach((group, groupIndex) => {
    const startAngle = groupIndex * span;
    sectors.push({
      zoneId: group.zoneId,
      name: group.name,
      startAngle,
      endAngle: startAngle + span,
      count: group.items.length,
    });
    group.items.forEach((node, index) => {
      const angle = startAngle + (span * (index + 0.5)) / group.items.length;
      const radius =
        node.proximity === null
          ? OUTER
          : INNER + (1 - node.proximity / 100) * (OUTER - INNER - 6);
      const radians = ((angle - 90) * Math.PI) / 180;
      nodes.push({
        ...node,
        x: CENTER + radius * Math.cos(radians),
        y: CENTER + radius * Math.sin(radians),
      });
    });
  });

  return { nodes, sectors };
}
