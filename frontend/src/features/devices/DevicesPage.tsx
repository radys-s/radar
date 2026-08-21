import { useState } from "react";
import type { DeviceV1 } from "../../api/types";
import type { ApiResource } from "../../hooks/useApiResource";
import { AsyncState, EmptyState } from "../../components/AsyncState";
import { DeviceTable } from "../../components/DeviceTable";
import { PageHeader } from "../../components/PageHeader";
import { RefreshIcon } from "../../components/icons";
import { Reveal } from "../../motion/Reveal";

interface DevicesPageProps {
  devices: ApiResource<DeviceV1[]>;
  onOpenSource?: () => void;
}

export function DevicesPage({ devices, onOpenSource }: DevicesPageProps) {
  const [searchQuery, setSearchQuery] = useState("");

  const filteredDevices = devices.data?.filter((device) => {
    const query = searchQuery.toLowerCase().trim();
    if (!query) return true;
    return (
      (device.reported_name?.toLowerCase().includes(query) ?? false) ||
      device.mac.toLowerCase().includes(query.replace(/:/g, "")) ||
      (device.last_ip?.includes(query) ?? false)
    );
  }) ?? [];

  return (
    <div className="page">
      <PageHeader
        eyebrow="Viditelný snapshot routeru"
        title="Zařízení"
        description="Klienti, které router aktuálně hlásí nebo které byly dříve zachyceny v historii."
        action={
          <button className="button button-secondary" onClick={devices.reload} type="button">
            <RefreshIcon /> Obnovit
          </button>
        }
      />
      <Reveal as="section" className="panel" aria-labelledby="device-list-title">
        <div className="panel-heading">
          <div>
            <h2 id="device-list-title">Známá zařízení</h2>
            <p>MAC adresa je zobrazena v jednotném formátu.</p>
          </div>
          {devices.data && <span className="count-pill">{devices.data.length}</span>}
        </div>
        <label className="search-filter" htmlFor="device-search">
          <span className="search-label">Filtrovat</span>
          <input
            id="device-search"
            type="search"
            placeholder="Jméno, MAC nebo IP…"
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
            aria-describedby="device-search-hint"
          />
          <span id="device-search-hint" className="search-hint">
            {searchQuery && devices.data && filteredDevices.length !== devices.data.length && (
              <>
                Zobrazeno {filteredDevices.length} z {devices.data.length}
              </>
            )}
          </span>
        </label>
        <AsyncState resource={devices} loadingLabel="Načítám zařízení…">
          {(items) => items.length === 0 ? (
            <EmptyState
              title="Zatím žádná zařízení"
              description="Odešlete první viditelný snapshot ze stránky routeru."
              action={onOpenSource && (
                <button className="button button-secondary empty-action" onClick={onOpenSource} type="button">
                  Jak přidat zařízení
                </button>
              )}
            />
          ) : <DeviceTable devices={filteredDevices} />}
        </AsyncState>
      </Reveal>
    </div>
  );
}
