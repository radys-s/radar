(function exposeParser(globalScope) {
  "use strict";

  const FIELD_ALIASES = Object.freeze({
    mac: ["mac", "mac address", "mac adresa"],
    ip: ["ip", "ip address", "ip adresa"],
    reported_name: ["name", "device name", "client name", "nazev", "nazev zarizeni"],
    band: ["band", "wifi band", "pasmo"],
    link_rate_mbps: ["link rate", "link speed", "connection speed", "rychlost spojeni"],
    rx_rate_mbps: ["rx rate", "receive rate", "rx speed", "rychlost prijmu"],
    tx_rate_mbps: ["tx rate", "transmit rate", "tx speed", "rychlost odesilani"],
    connected_seconds: ["connected time", "connection time", "uptime", "doba pripojeni"],
    active: ["active", "status", "aktivni", "stav"]
  });

  function normalizeLabel(value) {
    return String(value ?? "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/\([^)]*\)/g, " ")
      .replace(/[_/]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function normalizeMac(value) {
    const compact = String(value ?? "").replace(/[:.\-\s]/g, "");
    if (!/^[0-9a-f]{12}$/i.test(compact)) {
      throw new Error(`Neplatná MAC adresa ve viditelné tabulce: ${String(value)}`);
    }
    return compact.toLowerCase().match(/.{2}/g).join(":");
  }

  function nullableText(value) {
    const normalized = String(value ?? "").trim();
    return normalized && normalized !== "-" && !/^n\/?a$/i.test(normalized) ? normalized : null;
  }

  function parseIp(value) {
    const text = nullableText(value);
    if (text === null) return null;
    const ipv4 = text.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
    if (ipv4 && ipv4.slice(1).every((part) => Number(part) <= 255)) return text;
    if (/^[0-9a-f:]+$/i.test(text) && text.includes(":")) return text.toLowerCase();
    throw new Error(`Neplatná IP adresa ve viditelné tabulce: ${text}`);
  }

  function parseRateMbps(value) {
    const text = nullableText(value);
    if (text === null) return null;
    const match = text.replace(",", ".").match(/^(\d+(?:\.\d+)?)\s*(mbps|mbit\/?s|m|gbps|gbit\/?s|g)?$/i);
    if (!match) throw new Error(`Neznámý formát linkové rychlosti: ${text}`);
    const numeric = Number(match[1]);
    const unit = (match[2] || "mbps").toLowerCase();
    const result = unit.startsWith("g") ? numeric * 1000 : numeric;
    if (!Number.isFinite(result) || result < 0) {
      throw new Error(`Neplatná linková rychlost: ${text}`);
    }
    return result;
  }

  function parseBand(value) {
    const text = nullableText(value);
    if (text === null) return null;
    const normalized = normalizeLabel(text).replace(/\s+/g, "");
    if (["2.4", "2.4g", "2.4ghz"].includes(normalized)) return "2.4_ghz";
    if (["5", "5g", "5ghz"].includes(normalized)) return "5_ghz";
    if (["6", "6g", "6ghz"].includes(normalized)) return "6_ghz";
    throw new Error(`Neznámý formát pásma: ${text}`);
  }

  function parseConnectedSeconds(value) {
    const text = nullableText(value);
    if (text === null) return null;
    if (/^\d+$/.test(text)) return Number(text);

    const clock = text.match(/^(?:(\d+)d\s+)?(\d{1,2}):(\d{2}):(\d{2})$/i);
    if (clock) {
      return Number(clock[1] || 0) * 86400 + Number(clock[2]) * 3600 + Number(clock[3]) * 60 + Number(clock[4]);
    }

    const duration = text.match(/^(?:(\d+)d\s*)?(?:(\d+)h\s*)?(?:(\d+)m\s*)?(?:(\d+)s\s*)?$/i);
    if (duration && duration.slice(1).some((part) => part !== undefined)) {
      return Number(duration[1] || 0) * 86400 + Number(duration[2] || 0) * 3600 + Number(duration[3] || 0) * 60 + Number(duration[4] || 0);
    }

    const localized = normalizeLabel(text).replace(/,/g, ".");
    const localizedToken = /(\d+(?:\.\d+)?)\s*(hodin|hod|h|minut|min|m|sekund|sek|s|dny|dni|den|d)/g;
    let totalSeconds = 0;
    let matchedText = "";
    for (const match of localized.matchAll(localizedToken)) {
      const amount = Number(match[1]);
      const unit = match[2];
      matchedText += match[0];
      if (["d", "den", "dny", "dni"].includes(unit)) totalSeconds += amount * 86400;
      else if (["h", "hod", "hodin"].includes(unit)) totalSeconds += amount * 3600;
      else if (["m", "min", "minut"].includes(unit)) totalSeconds += amount * 60;
      else totalSeconds += amount;
    }
    if (matchedText && localized.replace(localizedToken, "").trim() === "") {
      return Math.round(totalSeconds);
    }
    throw new Error(`Neznámý formát doby připojení: ${text}`);
  }

  function parseTxRxRate(value) {
    const text = nullableText(value);
    if (text === null) return {tx_rate_mbps: null, rx_rate_mbps: null};
    const match = text.replace(/,/g, ".").match(/^(\d+(?:\.\d+)?)\s*\/\s*(\d+(?:\.\d+)?)$/);
    if (!match) throw new Error(`Neznámý formát Tx/Rx linkové rychlosti: ${text}`);
    return {
      tx_rate_mbps: Number(match[1]),
      rx_rate_mbps: Number(match[2])
    };
  }

  function parseActive(value) {
    const text = nullableText(value);
    if (text === null) return null;
    const normalized = normalizeLabel(text);
    if (["active", "online", "connected", "yes", "ano", "aktivni", "pripojeno"].includes(normalized)) return true;
    if (["inactive", "offline", "disconnected", "no", "ne", "neaktivni", "odpojeno"].includes(normalized)) return false;
    throw new Error(`Neznámý formát aktivity: ${text}`);
  }

  function headerMap(headers) {
    const mapping = {};
    headers.map(normalizeLabel).forEach((header, index) => {
      for (const [field, aliases] of Object.entries(FIELD_ALIASES)) {
        if (aliases.includes(header)) {
          if (mapping[field] !== undefined) throw new Error(`Duplicitní sloupec: ${header}`);
          mapping[field] = index;
        }
      }
    });
    if (mapping.mac === undefined) throw new Error("Tabulka nemá rozpoznaný sloupec MAC.");
    if (!["band", "link_rate_mbps", "rx_rate_mbps", "tx_rate_mbps"].some((field) => mapping[field] !== undefined)) {
      throw new Error("Tabulka nemá rozpoznané pásmo ani linkovou/RX/TX rychlost.");
    }
    return mapping;
  }

  function parseRows(headers, rows) {
    const mapping = headerMap(headers);
    const clients = rows
      .filter((row) => row.some((cell) => String(cell ?? "").trim()))
      .map((row) => ({
        mac: normalizeMac(row[mapping.mac]),
        ip: mapping.ip === undefined ? null : parseIp(row[mapping.ip]),
        reported_name: mapping.reported_name === undefined ? null : nullableText(row[mapping.reported_name]),
        band: mapping.band === undefined ? null : parseBand(row[mapping.band]),
        link_rate_mbps: mapping.link_rate_mbps === undefined ? null : parseRateMbps(row[mapping.link_rate_mbps]),
        rx_rate_mbps: mapping.rx_rate_mbps === undefined ? null : parseRateMbps(row[mapping.rx_rate_mbps]),
        tx_rate_mbps: mapping.tx_rate_mbps === undefined ? null : parseRateMbps(row[mapping.tx_rate_mbps]),
        connected_seconds: mapping.connected_seconds === undefined ? null : parseConnectedSeconds(row[mapping.connected_seconds]),
        active: mapping.active === undefined ? null : parseActive(row[mapping.active])
      }));

    if (clients.length === 0) throw new Error("Rozpoznaná tabulka neobsahuje žádné viditelné klienty.");
    const uniqueMacs = new Set(clients.map((client) => client.mac));
    if (uniqueMacs.size !== clients.length) throw new Error("Viditelná tabulka obsahuje duplicitní MAC adresu.");
    return clients;
  }

  function isVisible(element) {
    const style = globalScope.getComputedStyle(element);
    return style.display !== "none" && style.visibility !== "hidden" && element.getClientRects().length > 0;
  }

  function cellText(cell) {
    return String(cell.innerText || cell.textContent || "").trim();
  }

  function parseTpLinkBe550Client(fields) {
    const rates = parseTxRxRate(fields.tx_rx_rate);
    return {
      mac: normalizeMac(fields.mac),
      ip: parseIp(fields.ip),
      reported_name: nullableText(fields.reported_name),
      band: parseBand(fields.band),
      link_rate_mbps: null,
      rx_rate_mbps: rates.rx_rate_mbps,
      tx_rate_mbps: rates.tx_rate_mbps,
      connected_seconds: parseConnectedSeconds(fields.connected_time),
      active: true
    };
  }

  function directCells(row) {
    return Array.from(row.children).filter((child) => child.tagName === "TD");
  }

  function tpLinkDetailFields(row) {
    const detailRow = row.nextElementSibling;
    if (!detailRow || !detailRow.classList.contains("su-table__expand-row") || !isVisible(detailRow)) {
      return {tx_rx_rate: null, connected_time: null};
    }

    for (const detailTable of detailRow.querySelectorAll("table.su-table__body")) {
      if (!isVisible(detailTable)) continue;
      const headers = Array.from(detailTable.querySelectorAll(":scope > thead th"), cellText).map(normalizeLabel);
      const txRxIndex = headers.findIndex((header) => header.includes("tx rx rychlost"));
      const durationIndex = headers.findIndex((header) => header === "trvani");
      if (txRxIndex < 0 || durationIndex < 0) continue;
      const valueRow = detailTable.querySelector(":scope > tbody > tr.su-table__row");
      if (!valueRow || !isVisible(valueRow)) continue;
      const cells = directCells(valueRow);
      return {
        tx_rx_rate: cells[txRxIndex] ? cellText(cells[txRxIndex]) : null,
        connected_time: cells[durationIndex] ? cellText(cells[durationIndex]) : null
      };
    }
    return {tx_rx_rate: null, connected_time: null};
  }

  function parseTpLinkBe550VisibleDocument(documentObject) {
    for (const table of documentObject.querySelectorAll("table.su-table__body")) {
      if (!isVisible(table)) continue;
      const headers = Array.from(table.querySelectorAll(":scope > thead th"), cellText).map(normalizeLabel);
      if (!headers.includes("informace o zarizeni") || !headers.includes("rozhrani")) continue;

      const rows = Array.from(table.querySelectorAll(":scope > tbody > tr.su-table__row.expandable"))
        .filter(isVisible);
      const clients = rows.map((row) => {
        const cells = directCells(row);
        const infoCell = cells[1];
        const bandCell = cells[2];
        if (!infoCell || !bandCell) throw new Error("Řádek BE550 nemá očekávané sloupce zařízení a rozhraní.");
        const detail = tpLinkDetailFields(row);
        return parseTpLinkBe550Client({
          reported_name: infoCell.querySelector(".name")?.textContent,
          mac: infoCell.querySelector(".mac")?.textContent,
          ip: infoCell.querySelector(".ip")?.textContent,
          band: bandCell.querySelector(".tag")?.textContent,
          tx_rx_rate: detail.tx_rx_rate,
          connected_time: detail.connected_time
        });
      });
      if (clients.length === 0) throw new Error("Viditelná tabulka BE550 neobsahuje žádné klienty.");
      const uniqueMacs = new Set(clients.map((client) => client.mac));
      if (uniqueMacs.size !== clients.length) throw new Error("Viditelná tabulka BE550 obsahuje duplicitní MAC adresu.");
      return clients;
    }
    return null;
  }

  function parseVisibleDocument(documentObject) {
    const tpLinkClients = parseTpLinkBe550VisibleDocument(documentObject);
    if (tpLinkClients !== null) return tpLinkClients;

    const candidates = [];
    for (const table of documentObject.querySelectorAll("table")) {
      if (!isVisible(table)) continue;
      const headerCells = table.querySelectorAll("thead th");
      if (headerCells.length === 0) continue;
      const headers = Array.from(headerCells, cellText);
      try {
        headerMap(headers);
      } catch (_) {
        continue;
      }
      const rows = Array.from(table.querySelectorAll("tbody tr"))
        .filter(isVisible)
        .map((row) => Array.from(row.querySelectorAll("th, td"), cellText));
      candidates.push(parseRows(headers, rows));
    }
    if (candidates.length === 0) {
      throw new Error("Nebyla nalezena podporovaná viditelná klientská tabulka. Rozložení BE550 není rozpoznáno; žádná data nebyla odeslána.");
    }
    const clients = candidates.flat();
    const uniqueMacs = new Set(clients.map((client) => client.mac));
    if (uniqueMacs.size !== clients.length) {
      throw new Error("Více viditelných tabulek obsahuje stejné zařízení; žádná data nebyla odeslána.");
    }
    return clients;
  }

  const api = Object.freeze({
    normalizeLabel,
    normalizeMac,
    parseRateMbps,
    parseTxRxRate,
    parseBand,
    parseConnectedSeconds,
    parseRows,
    parseTpLinkBe550Client,
    parseVisibleDocument
  });
  globalScope.WifiCollectorParser = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
