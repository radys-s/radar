(function exposeTpLinkBe550Adapter(globalScope) {
  "use strict";

  const {normalizeLabel, parseIp, parseBand, parseConnectedSeconds, parseTpLinkBe550Client, isVisible, cellText, nullableText} =
    globalScope.WifiCollectorParser;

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

  function parse(documentObject) {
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

  const adapter = Object.freeze({
    id: "tplink-be550",
    label: "TP-Link BE550",
    matches: (location) => /^http:\/\/192\.168\.1\.1\/webpages\//.test(String(location?.href ?? "")),
    parse
  });
  globalScope.WifiCollectorAdapters = globalScope.WifiCollectorAdapters || [];
  globalScope.WifiCollectorAdapters.push(adapter);
  if (typeof module !== "undefined" && module.exports) module.exports = adapter;
})(typeof globalThis !== "undefined" ? globalThis : this);
