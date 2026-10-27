import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../api/client";
import type {
  CalibrationSessionV1,
  DeviceV1,
  ZoneV1,
} from "../../api/types";

interface CalibrationWizardProps {
  canManage: boolean;
  csrfToken: string;
  devices: DeviceV1[];
  zones: ZoneV1[];
  onCalibrationChanged: () => void;
}

const MINIMUM_USABLE_SAMPLES = 4;

function activeSessionFor(
  sessions: CalibrationSessionV1[],
  deviceId: string,
  zoneId: string,
): CalibrationSessionV1 | null {
  return (
    sessions.find(
      (candidate) =>
        candidate.status === "active" &&
        candidate.device_id === deviceId &&
        candidate.zone_id === zoneId,
    ) ??
    sessions.find((candidate) => candidate.status === "active") ??
    null
  );
}

export function CalibrationWizard({
  canManage,
  csrfToken,
  devices,
  zones,
  onCalibrationChanged,
}: CalibrationWizardProps) {
  const [deviceId, setDeviceId] = useState("");
  const [zoneId, setZoneId] = useState("");
  const [session, setSession] = useState<CalibrationSessionV1 | null>(null);
  const [busy, setBusy] = useState(false);
  const [recovering, setRecovering] = useState(canManage);
  const [error, setError] = useState<string | null>(null);
  const sessionRef = useRef<CalibrationSessionV1 | null>(null);
  // Mirrored in an effect, not during render: the polling interval below reads
  // it after commit, and writing a ref while rendering breaks concurrent React.
  useEffect(() => {
    sessionRef.current = session;
  }, [session]);

  const selectedDeviceId = deviceId || devices[0]?.id || "";
  const selectedZoneId = zoneId || zones[0]?.id || "";
  const canStart = canManage && !recovering && devices.length > 0 && zones.length >= 2;

  const refreshSessions = useCallback(async (signal?: AbortSignal) => {
    const sessions = await api.getCalibrationSessions(signal);
    return sessions;
  }, []);

  useEffect(() => {
    if (!canManage) return;
    const controller = new AbortController();

    async function recoverSession() {
      try {
        const sessions = await refreshSessions(controller.signal);
        if (controller.signal.aborted || sessions.length === 0) return;
        // Recovery is scoped to the device/zone the user is looking at, not
        // any active session in the system.
        const active =
          activeSessionFor(sessions, selectedDeviceId, selectedZoneId) ??
          activeSessionFor(sessions, "", "");
        if (active) {
          setSession(active);
          setDeviceId(active.device_id);
          setZoneId(active.zone_id);
        }
      } catch (caught) {
        if (!controller.signal.aborted) {
          setError(caught instanceof Error ? caught.message : "Stav kalibrace se nepodařilo načíst.");
        }
      } finally {
        if (!controller.signal.aborted) setRecovering(false);
      }
    }

    void recoverSession();
    return () => controller.abort();
  }, [canManage, refreshSessions, selectedDeviceId, selectedZoneId]);

  // While a session is active, poll for fresh sample counts so the user sees
  // live progress without reloading the page.
  useEffect(() => {
    if (!canManage || session?.status !== "active") return;
    const controller = new AbortController();
    const timer = setInterval(async () => {
      try {
        const sessions = await refreshSessions(controller.signal);
        const current = activeSessionFor(
          sessions,
          sessionRef.current?.device_id ?? "",
          sessionRef.current?.zone_id ?? "",
        );
        if (current) setSession(current);
      } catch (caught) {
        if (!controller.signal.aborted) {
          setError(caught instanceof Error ? caught.message : "Průběh kalibrace se nepodařilo aktualizovat.");
        }
      }
    }, 3_000);
    return () => {
      clearInterval(timer);
      controller.abort();
    };
  }, [canManage, refreshSessions, session?.status]);

  async function startCollection() {
    if (!selectedDeviceId || !selectedZoneId || !canStart) return;
    setBusy(true);
    setError(null);
    try {
      setSession(await api.startCalibration(selectedDeviceId, selectedZoneId, csrfToken));
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Kalibraci se nepodařilo spustit.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function confirmHere() {
    if (!selectedDeviceId || !selectedZoneId || !canStart) return;
    setBusy(true);
    setError(null);
    try {
      setSession(await api.confirmCalibration(selectedDeviceId, selectedZoneId, csrfToken));
      onCalibrationChanged();
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Měření se nepodařilo uložit jako zónu.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function stopCollection() {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      const completed = await api.stopCalibration(session.id, csrfToken);
      setSession(completed);
      onCalibrationChanged();
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Kalibraci se nepodařilo ukončit.",
      );
    } finally {
      setBusy(false);
    }
  }

  function resetWizard() {
    setSession(null);
    setZoneId("");
    setError(null);
  }

  if (!canManage) return null;

  const progress = session
    ? Math.min(100, Math.round((session.usable_sample_count / MINIMUM_USABLE_SAMPLES) * 100))
    : 0;

  return (
    <section className="panel calibration-panel" id="calibration" aria-labelledby="calibration-title">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">Skutečné snapshoty</span>
          <h2 id="calibration-title">Kalibrační průvodce</h2>
          <p>Zařízení → známá zóna → start a stop sběru.</p>
        </div>
        <span className="method-pill">link_fingerprint_v1</span>
      </div>

      <div className="calibration-content">
        {recovering ? (
          <div className="state-panel compact-state" aria-live="polite">
            <span className="spinner" aria-hidden="true" />
            <p>Kontroluji rozpracovanou kalibraci…</p>
          </div>
        ) : session?.status === "active" ? (
          <div className="collection-state" aria-live="polite">
            <span className="recording-indicator" aria-hidden="true" />
            <div>
              <span className="eyebrow">Sběr probíhá</span>
              <h3>Nasbírejte čtyři vzorky vybraného zařízení</h3>
              <p>
                Nechte zařízení na místě. V routeru u něj rozbalte „Více“. V doplňku
                klikněte „Načíst viditelná zařízení“, vyberte stejnou MAC adresu a potom
                „Nasbírat kalibraci (4× / 15 s)“.
              </p>
              <div className="sample-progress" aria-label={`${session.usable_sample_count} z ${MINIMUM_USABLE_SAMPLES} použitelných vzorků`}>
                <span className="sample-bar">
                  <i style={{ width: `${progress}%` }} />
                </span>
                <span className="sample-count">
                  {session.usable_sample_count} / {MINIMUM_USABLE_SAMPLES} použitelné vzorky
                  {session.sample_count > session.usable_sample_count && (
                    <em> · {session.sample_count} celkem</em>
                  )}
                </span>
              </div>
              <button className="button button-danger" disabled={busy} onClick={stopCollection} type="button">
                {busy ? "Ukončuji…" : "Zastavit sběr"}
              </button>
            </div>
          </div>
        ) : session?.status === "completed" ? (
          <div className="collection-state collection-complete" aria-live="polite">
            <span className="complete-indicator" aria-hidden="true">✓</span>
            <div>
              <span className="eyebrow">Zóna dokončena</span>
              <h3>Uloženo {session.usable_sample_count} použitelných vzorků</h3>
              <p>
                Pro model jsou nutné alespoň dvě různé zóny. Přesuňte zařízení a
                zopakujte sběr v další zóně.
              </p>
              <button className="button button-secondary" onClick={resetWizard} type="button">
                Kalibrovat další zónu
              </button>
            </div>
          </div>
        ) : (
          <div className="calibration-form-grid">
            <label>
              <span>1 · Zařízení</span>
              <select
                disabled={devices.length === 0}
                onChange={(event) => setDeviceId(event.target.value)}
                value={selectedDeviceId}
              >
                {devices.map((device) => (
                  <option key={device.id} value={device.id}>
                    {device.reported_name || device.mac}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <span>2 · Známá zóna</span>
              <select
                disabled={zones.length === 0}
                onChange={(event) => setZoneId(event.target.value)}
                value={selectedZoneId}
              >
                {zones.map((zone) => (
                  <option key={zone.id} value={zone.id}>{zone.name}</option>
                ))}
              </select>
            </label>
            <div className="calibration-start">
              <span>3 · Sběr</span>
              <button className="button button-primary" disabled={!canStart || busy} onClick={startCollection} type="button">
                {busy ? "Spouštím…" : "Spustit kalibraci"}
              </button>
              <button
                className="button button-secondary"
                disabled={!canStart || busy}
                onClick={confirmHere}
                title="Uloží posledních 30 s měření tohoto zařízení jako vzorky vybrané zóny"
                type="button"
              >
                Jsem tady
              </button>
            </div>
          </div>
        )}

        {!recovering && !canStart && !session && (
          <p className="inline-notice calibration-notice">
            {devices.length === 0
              ? "Nejdřív odešlete snapshot s alespoň jedním zařízením."
              : `Vytvořte ještě ${2 - zones.length} ${zones.length === 1 ? "zónu" : "zóny"}. Model vyžaduje alespoň dvě.`}
          </p>
        )}
        {error && <p className="form-error" role="alert">{error}</p>}
      </div>
    </section>
  );
}