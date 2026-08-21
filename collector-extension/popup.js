"use strict";

const BACKEND_URL = "http://127.0.0.1:8000/api/v1/snapshots";
const ROUTER_PAGE = /^http:\/\/192\.168\.1\.1\/webpages\//;
const button = document.querySelector("#collect");
const burstButton = document.querySelector("#collect-burst");
const liveButton = document.querySelector("#collect-live");
const loadTargetsButton = document.querySelector("#load-targets");
const targetSelect = document.querySelector("#calibration-device");
const statusOutput = document.querySelector("#status");
const workflow = globalThis.WifiCollectorWorkflow;
let busy = false;
let loadedTargets = [];

function setStatus(message, kind = "") {
  statusOutput.textContent = message;
  statusOutput.dataset.kind = kind;
}

function requestVisibleClients(tabId) {
  return new Promise((resolve, reject) => {
    chrome.tabs.sendMessage(tabId, {type: "COLLECT_VISIBLE_CLIENTS"}, (response) => {
      if (chrome.runtime.lastError) {
        reject(new Error("Na této stránce neběží povolený BE550 collector."));
        return;
      }
      if (!response?.ok) {
        reject(new Error(response?.error || "Viditelnou tabulku se nepodařilo bezpečně přečíst."));
        return;
      }
      resolve(response.clients);
    });
  });
}

function syncControls() {
  button.disabled = busy;
  liveButton.disabled = busy;
  loadTargetsButton.disabled = busy;
  targetSelect.disabled = busy || loadedTargets.length === 0;
  burstButton.disabled = busy || !targetSelect.value;
}

function setBusy(nextBusy) {
  busy = nextBusy;
  syncControls();
}

function delay(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

async function visibleClientsFromActiveRouter() {
  const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
  if (!tab?.id || !ROUTER_PAGE.test(tab.url || "")) {
    throw new Error("Otevřete přihlášenou stránku http://192.168.1.1/webpages/ se seznamem klientů.");
  }
  return requestVisibleClients(tab.id);
}

function renderCalibrationTargets(clients) {
  const previousSelection = targetSelect.value;
  const targets = workflow.calibrationTargets(clients);
  const readyTargets = targets.filter((target) => target.ready);

  targetSelect.replaceChildren();
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = readyTargets.length
    ? "Vyberte zařízení"
    : "Žádné zařízení nemá viditelné Tx/Rx";
  targetSelect.append(placeholder);

  targets.forEach((target) => {
    const option = document.createElement("option");
    option.value = target.mac;
    option.disabled = !target.ready;
    option.textContent = target.ready
      ? `${target.label} · Tx/Rx připraveno`
      : `${target.label} · rozbalte Více`;
    targetSelect.append(option);
  });

  loadedTargets = targets;
  if (readyTargets.some((target) => target.mac === previousSelection)) {
    targetSelect.value = previousSelection;
  } else if (readyTargets.length === 1) {
    targetSelect.value = readyTargets[0].mac;
  }
  syncControls();
  return readyTargets;
}

async function collectAndSend({targetMac = null} = {}) {
  const clients = await visibleClientsFromActiveRouter();
  const target = targetMac
    ? workflow.requireCalibrationTarget(clients, targetMac)
    : null;
  const clientsWithLinkRates = clients.filter(workflow.hasCalibrationRates);
  const payload = {
    schema_version: "1.0",
    idempotency_key: crypto.randomUUID(),
    captured_at: new Date().toISOString(),
    source: {
      source_key: "tplink-archer-be550-v2-visible-dom",
      name: "TP-Link Archer BE550 v2 visible UI",
      kind: "router_ui_visible"
    },
    clients
  };
  const response = await fetch(BACKEND_URL, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload),
    credentials: "omit",
    cache: "no-store",
    redirect: "error"
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail || `Backend vrátil HTTP ${response.status}.`);
  }
  return {
    result: await response.json(),
    clientsWithLinkRates: clientsWithLinkRates.length,
    target,
  };
}

loadTargetsButton.addEventListener("click", async () => {
  setBusy(true);
  setStatus("Čtu viditelná zařízení; nic neodesílám…");
  try {
    const clients = await visibleClientsFromActiveRouter();
    const readyTargets = renderCalibrationTargets(clients);
    if (readyTargets.length === 0) {
      throw new Error(
        "U cílového zařízení nejdřív rozbalte „Více“ a potom seznam načtěte znovu.",
      );
    }
    setStatus(
      readyTargets.length === 1
        ? `Cíl ${readyTargets[0].label} je připravený. Zkontrolujte ho a spusťte sérii.`
        : `Nalezeno ${readyTargets.length} zařízení s Tx/Rx. Vyberte přesný cíl kalibrace.`,
      "success",
    );
  } catch (error) {
    setStatus(error instanceof Error ? error.message : String(error), "error");
  } finally {
    setBusy(false);
  }
});

targetSelect.addEventListener("change", () => {
  syncControls();
  const selected = loadedTargets.find((target) => target.mac === targetSelect.value);
  if (selected) setStatus(`Vybraný cíl: ${selected.label}.`, "success");
});

button.addEventListener("click", async () => {
  setBusy(true);
  setStatus("Čtu pouze viditelný DOM…");
  try {
    const {result, clientsWithLinkRates} = await collectAndSend();
    setStatus(
      `Odesláno ${result.observation_count} zařízení; Tx/Rx detail je dostupný u ${clientsWithLinkRates}.`,
      "success",
    );
  } catch (error) {
    setStatus(error instanceof Error ? error.message : String(error), "error");
  } finally {
    setBusy(false);
  }
});

liveButton.addEventListener("click", async () => {
  setBusy(true);
  try {
    const results = await workflow.runBurst({
      send: () => collectAndSend(),
      sleep: delay,
      onProgress: (index, samples) =>
        setStatus(`Měřím polohu, vzorek ${index}/${samples}…`),
    });
    const last = results[results.length - 1];
    setStatus(
      `Série ${results.length}/${results.length} odeslána za ${last.result.observation_count} zařízení; `
        + `Tx/Rx detail je dostupný u ${last.clientsWithLinkRates}. Otevřete Radar pro odhad zóny.`,
      "success",
    );
  } catch (error) {
    setStatus(error instanceof Error ? error.message : String(error), "error");
  } finally {
    setBusy(false);
  }
});

burstButton.addEventListener("click", async () => {
  const targetMac = targetSelect.value;
  if (!targetMac) {
    setStatus("Nejdřív načtěte a vyberte konkrétní cílové zařízení.", "error");
    return;
  }
  setBusy(true);
  try {
    const results = await workflow.runBurst({
      send: () => collectAndSend({targetMac}),
      sleep: delay,
      onProgress: (index, samples) =>
        setStatus(`Ověřuji cíl a sbírám kalibrační vzorek ${index}/${samples}…`),
    });
    const {target} = results[results.length - 1];
    setStatus(
      `Kalibrační série ${results.length}/${results.length} pro ${workflow.targetLabel(target)} byla odeslána.`,
      "success",
    );
  } catch (error) {
    setStatus(error instanceof Error ? error.message : String(error), "error");
  } finally {
    setBusy(false);
  }
});

syncControls();
