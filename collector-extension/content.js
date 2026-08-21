"use strict";

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || message.type !== "COLLECT_VISIBLE_CLIENTS") return false;
  try {
    const clients = globalThis.WifiCollectorParser.parseVisibleDocument(document);
    sendResponse({ok: true, clients});
  } catch (error) {
    sendResponse({ok: false, error: error instanceof Error ? error.message : String(error)});
  }
  return false;
});

