"use strict";

(function exposeWorkflow(globalScope) {
  function normalizedMac(value) {
    return String(value ?? "").trim().toLowerCase();
  }

  function hasCalibrationRates(client) {
    return [client?.rx_rate_mbps, client?.tx_rate_mbps].every(
      (value) => typeof value === "number" && Number.isFinite(value) && value >= 0,
    );
  }

  function targetLabel(client) {
    const name = String(client?.reported_name ?? "").trim();
    const mac = normalizedMac(client?.mac).toUpperCase();
    return name ? `${name} · ${mac}` : mac;
  }

  function calibrationTargets(clients) {
    if (!Array.isArray(clients)) {
      throw new Error("Seznam klientů nemá očekávaný formát.");
    }

    return clients.map((client) => ({
      label: targetLabel(client),
      mac: normalizedMac(client.mac),
      ready: hasCalibrationRates(client),
    }));
  }

  function requireCalibrationTarget(clients, targetMac) {
    const selectedMac = normalizedMac(targetMac);
    if (!selectedMac) {
      throw new Error("Nejdřív vyberte konkrétní cílové zařízení kalibrace.");
    }

    const target = clients.find((client) => normalizedMac(client.mac) === selectedMac);
    if (!target) {
      throw new Error(
        `Cílové zařízení ${selectedMac.toUpperCase()} už není ve viditelné tabulce routeru.`,
      );
    }
    if (!hasCalibrationRates(target)) {
      throw new Error(
        `U cílového zařízení ${targetLabel(target)} rozbalte „Více“, aby byly vidět jeho Tx/Rx rychlosti.`,
      );
    }
    return target;
  }

  const BURST_SAMPLES = 4;
  const BURST_INTERVAL_MS = 5000;

  /**
   * Sends a series of snapshots spaced over time. One snapshot can never satisfy
   * the backend minimum, so both calibration and live measurement collect a burst.
   * `send` and `sleep` are injected so the sequencing stays testable.
   */
  async function runBurst({send, sleep, onProgress, samples = BURST_SAMPLES, intervalMs = BURST_INTERVAL_MS}) {
    if (typeof send !== "function") throw new Error("runBurst requires a send function.");
    if (typeof sleep !== "function") throw new Error("runBurst requires a sleep function.");
    if (!Number.isInteger(samples) || samples < 1) {
      throw new Error("runBurst requires a positive whole sample count.");
    }

    const results = [];
    for (let index = 1; index <= samples; index += 1) {
      if (typeof onProgress === "function") onProgress(index, samples);
      results.push(await send(index));
      if (index < samples) await sleep(intervalMs);
    }
    return results;
  }

  const api = Object.freeze({
    BURST_INTERVAL_MS,
    BURST_SAMPLES,
    calibrationTargets,
    hasCalibrationRates,
    requireCalibrationTarget,
    runBurst,
    targetLabel,
  });
  globalScope.WifiCollectorWorkflow = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
