(function exposeRegistry(globalScope) {
  "use strict";

  // Adaptér řeší jeden model routeru: matches(location) vybere stránku,
  // parse(document) vrátí klienty nebo null, když rozložení nesedí.
  // Když žádný adaptér nesedí, použije se obecný parser podle hlaviček sloupců.
  function selectAdapter(adapters, location) {
    return adapters.find((adapter) => adapter.matches(location)) ?? null;
  }

  function collectClients(documentObject, location, adapters, genericParse) {
    const adapter = selectAdapter(adapters, location);
    if (adapter) {
      const clients = adapter.parse(documentObject);
      if (clients !== null) return clients;
    }
    return genericParse(documentObject);
  }

  function parseVisibleDocument(documentObject, location = globalScope.location) {
    return collectClients(
      documentObject,
      location,
      globalScope.WifiCollectorAdapters || [],
      globalScope.WifiCollectorParser.parseVisibleDocument
    );
  }

  const api = Object.freeze({selectAdapter, collectClients, parseVisibleDocument});
  globalScope.WifiCollectorRegistry = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
