"""Which network Radar is on right now, shared between the probe loop and the API."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ActiveNetwork:
    """Written by the probe loop every cycle, read by every request.

    `network_id` is None when the network cannot be identified (no route, a VPN
    hiding the gateway). `trusted` mirrors the consent gate: only a trusted
    network is measured, and only its data is shown.
    """

    network_id: str | None = None
    trusted: bool = False

    @property
    def usable_id(self) -> str | None:
        return self.network_id if self.trusted else None
