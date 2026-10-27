import { useState } from "react";
import { api } from "../api/client";
import type { ActiveNetworkV1 } from "../api/types";
import type { ApiResource } from "../hooks/useApiResource";

interface NetworkBannerProps {
  active: ApiResource<ActiveNetworkV1>;
  canManage: boolean;
  csrfToken: string;
  onChanged: () => void;
}

export function NetworkBanner({ active, canManage, csrfToken, onChanged }: NetworkBannerProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (active.data === null) return null;
  const { network, legacy_available: legacyAvailable } = active.data;

  if (network === null) {
    return (
      <section className="network-banner" data-state="unknown" role="status">
        <div>
          <strong>Síť se nepodařilo rozpoznat</strong>
          <p>Radar zatím nic neměří. Zkontrolujte, že je počítač připojený k Wi-Fi a nejede přes VPN.</p>
        </div>
      </section>
    );
  }

  if (network.trusted) {
    return (
      <div className="network-banner network-banner-chip" data-state="trusted">
        <span className="live-dot" aria-hidden="true" />
        <span>Síť: <strong>{network.name}</strong></span>
        {network.gateway_ip && <code>{network.gateway_ip}</code>}
      </div>
    );
  }

  async function confirm(adoptLegacy: boolean, scope: "lan" | "own_device" = "lan") {
    if (network === null) return;
    setBusy(true);
    setError(null);
    try {
      await api.trustNetwork(network.id, adoptLegacy, csrfToken, scope);
      onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Potvrzení se nepodařilo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="network-banner" data-state="untrusted" role="alert">
      <div>
        <strong>Nová síť: {network.name}</strong>
        <p>
          Radar na ní zatím nic neměří ani neukládá. Potvrďte, že je to vaše síť, nebo
          síť, kde smíte měřit. Cizí sítě Radar nesonduje.
        </p>
        <p>
          Na cizí síti (škola, eduroam) zvolte „Moje zařízení“: Radar pak čte jen Wi-Fi kartu
          tohoto počítače a žádná jiná zařízení nikdy neosloví.
        </p>
        {network.gateway_ip && <code>Brána {network.gateway_ip}</code>}
        {error && <p className="network-banner-error">{error}</p>}
      </div>
      {canManage ? (
        <div className="network-banner-actions">
          <button className="button button-primary" disabled={busy} onClick={() => void confirm(false)} type="button">
            Tohle je nová síť
          </button>
          {legacyAvailable && (
            <button className="button button-secondary" disabled={busy} onClick={() => void confirm(true)} type="button">
              Tohle je síť, na které jsem dosud měřil
            </button>
          )}
          <button className="button button-secondary" disabled={busy} onClick={() => void confirm(false, "own_device")} type="button">
            Moje zařízení na cizí síti (měří jen tento počítač)
          </button>
        </div>
      ) : (
        <p>Potvrdit síť může jen správce.</p>
      )}
    </section>
  );
}
