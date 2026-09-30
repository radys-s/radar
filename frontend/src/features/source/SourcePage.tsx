import type { CapabilitiesV1, HealthV1 } from "../../api/types";
import type { ApiResource } from "../../hooks/useApiResource";
import { AsyncState } from "../../components/AsyncState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { API_BASE_URL } from "../../api/client";
import { Reveal } from "../../motion/Reveal";

interface SourcePageProps {
  capabilities: ApiResource<CapabilitiesV1>;
  health: ApiResource<HealthV1>;
}

const capabilityNames: Array<[string, string]> = [
  ["mac", "MAC adresa"],
  ["ip", "IP adresa"],
  ["reported_name", "Název"],
  ["band", "Pásmo (doplněk routeru)"],
  ["rtt_ms", "Odezva (vlastní sonda)"],
  ["rtt_jitter_ms", "Kolísání odezvy"],
  ["loss_ratio", "Ztráty paketů"],
  ["link_rate_mbps", "Linková rychlost"],
  ["rx_rate_mbps", "RX rychlost (doplněk routeru)"],
  ["tx_rate_mbps", "TX rychlost (doplněk routeru)"],
  ["connected_seconds", "Doba připojení"],
  ["active", "Aktivita"],
  ["rssi", "Síla signálu RSSI"],
];

export function SourcePage({ capabilities, health }: SourcePageProps) {
  return (
    <div className="page">
      <PageHeader
        eyebrow="Nastavení sběru"
        title="Zdroje dat"
        description="Radar měří odezvu zařízení sám na jakékoli Wi-Fi síti. Doplněk pro router je volitelný a přidává pásmo a linkové rychlosti."
      />

      <div className="split-layout source-layout">
        <Reveal as="section" className="panel" aria-labelledby="workflow-title">
          <div className="panel-heading">
            <div>
              <h2 id="workflow-title">Volitelný doplněk pro router</h2>
              <p>Zařízení se objeví i bez něj, díky vlastní sondě. Doplněk zpřesní odhad pokojů, ale funguje jen s podporovaným routerem.</p>
            </div>
          </div>
          <ol className="workflow-list">
            <li>
              <span>1</span>
              <div><strong>Otevřete administraci routeru</strong><p>Přihlaste se běžným způsobem přímo v Chrome.</p></div>
            </li>
            <li>
              <span>2</span>
              <div><strong>Zobrazte seznam klientů</strong><p>Pro kalibraci rozbalte u přesného zařízení „Více“, aby byly vidět jeho Tx/Rx linkové rychlosti.</p></div>
            </li>
            <li>
              <span>3</span>
              <div><strong>Načtěte viditelná zařízení</strong><p>V doplňku klikněte „Načíst viditelná zařízení“. Tento krok pouze připraví náhled a nic neodesílá.</p></div>
            </li>
            <li>
              <span>4</span>
              <div><strong>Odešlete snapshot nebo kalibraci</strong><p>Pro kalibraci vyberte stejnou cílovou MAC jako v Radaru a použijte „Nasbírat kalibraci (4× / 15 s)“.</p></div>
            </li>
          </ol>
        </Reveal>

        <Reveal as="section" className="panel" aria-labelledby="status-title">
          <div className="panel-heading">
            <div>
              <h2 id="status-title">Stav lokálního API</h2>
              <p className="api-address">{API_BASE_URL}</p>
            </div>
          </div>
          <AsyncState resource={health} loadingLabel="Kontroluji API…">
            {(value) => (
              <div className="source-status-row">
                <span>Služba backendu</span>
                <StatusBadge
                  active={value.status === "ok"}
                  activeLabel="Dostupná"
                  inactiveLabel="Omezená"
                />
              </div>
            )}
          </AsyncState>
          <AsyncState resource={capabilities} loadingLabel="Načítám schopnosti zdroje…">
            {(value) => (
              <>
                <div className="source-meta">
                  <span>Zdroj</span><strong>Viditelná stránka routeru</strong>
                  <span>Metoda lokalizace</span><strong>{value.localization_method}</strong>
                  <span>Minimální počet zón</span><strong>{value.minimum_zones}</strong>
                  <span>Vzorků na zónu</span><strong>min. {value.minimum_samples_per_zone}</strong>
                  <span>Časové okno</span><strong>{value.calibration_window_seconds} s</strong>
                </div>
                <div className="capability-grid">
                  {capabilityNames.map(([key, label]) => (
                    <div className="capability-item" data-enabled={value.observed_fields.includes(key)} key={key}>
                      <span aria-hidden="true">{value.observed_fields.includes(key) ? "✓" : "—"}</span>
                      {label}
                    </div>
                  ))}
                </div>
                {!value.rssi_available && (
                  <p className="inline-notice">
                    Routery neposkytují RSSI. Hrubý odhad zóny se proto po kalibraci opírá o odezvu, její kolísání a ztráty, a je-li doplněk zapojen, i o pásmo a linkové rychlosti.
                  </p>
                )}
              </>
            )}
          </AsyncState>
        </Reveal>
      </div>
    </div>
  );
}
