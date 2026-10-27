import { useState } from "react";
import { api } from "../../api/client";
import type { DeviceV1 } from "../../api/types";
import type { ApiResource } from "../../hooks/useApiResource";
import { AsyncState, EmptyState } from "../../components/AsyncState";
import { DeviceTable } from "../../components/DeviceTable";
import { PageHeader } from "../../components/PageHeader";
import { RefreshIcon } from "../../components/icons";
import { Reveal } from "../../motion/Reveal";
import { normalizeMac } from "../../utils/format";

interface DevicesPageProps {
  devices: ApiResource<DeviceV1[]>;
  onOpenSource?: () => void;
  csrfToken?: string;
}

export function DevicesPage({ devices, onOpenSource, csrfToken }: DevicesPageProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [mergeSource, setMergeSource] = useState<DeviceV1 | null>(null);
  const [mergeTarget, setMergeTarget] = useState("");
  const [mergeError, setMergeError] = useState<string | null>(null);
  const [merging, setMerging] = useState(false);

  const mergeCandidates = devices.data?.filter((device) => device.id !== mergeSource?.id) ?? [];

  const openMerge = (device: DeviceV1) => {
    setMergeSource(device);
    setMergeTarget("");
    setMergeError(null);
  };

  const confirmMerge = async () => {
    if (!mergeSource || !mergeTarget || !csrfToken) return;
    setMerging(true);
    setMergeError(null);
    try {
      await api.mergeDevice(mergeSource.id, mergeTarget, csrfToken);
      setMergeSource(null);
      devices.reload();
    } catch (error) {
      setMergeError(error instanceof Error ? error.message : "Sloučení se nepovedlo.");
    } finally {
      setMerging(false);
    }
  };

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
        {mergeSource && (
          <div className="merge-panel" role="group" aria-label="Sloučit zařízení">
            <p>
              Telefony mění MAC adresu. Historie zařízení{" "}
              <strong>{mergeSource.reported_name || normalizeMac(mergeSource.mac)}</strong> se přesune
              k vybranému zařízení a stará adresa se bude vždy přiřazovat k němu.
            </p>
            <label htmlFor="merge-target">
              <span className="search-label">Je to stejné zařízení jako</span>
              <select
                id="merge-target"
                value={mergeTarget}
                onChange={(event) => setMergeTarget(event.target.value)}
              >
                <option value="">Vyberte zařízení…</option>
                {mergeCandidates.map((device) => (
                  <option key={device.id} value={device.id}>
                    {device.reported_name || "Neznámé zařízení"} · {normalizeMac(device.mac)}
                  </option>
                ))}
              </select>
            </label>
            {mergeError && <p role="alert" className="form-error">{mergeError}</p>}
            <div className="merge-actions">
              <button
                className="button"
                disabled={!mergeTarget || merging}
                onClick={confirmMerge}
                type="button"
              >
                Sloučit
              </button>
              <button className="button button-secondary" onClick={() => setMergeSource(null)} type="button">
                Zrušit
              </button>
            </div>
          </div>
        )}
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
          ) : <DeviceTable devices={filteredDevices} onMerge={csrfToken ? openMerge : undefined} />}
        </AsyncState>
      </Reveal>
    </div>
  );
}
