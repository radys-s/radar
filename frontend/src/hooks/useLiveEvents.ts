import { useEffect } from "react";
import { API_BASE_URL } from "../api/client";

function getWebSocketUrl(): string {
  const url = new URL(`${API_BASE_URL}/events`);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}

export function useLiveEvents(refreshFromRest: () => void): void {
  useEffect(() => {
    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let fallbackTimer: ReturnType<typeof setInterval> | null = null;
    let closedByApp = false;
    let connectionCount = 0;
    let retryCount = 0;

    function connect() {
      socket = new WebSocket(getWebSocketUrl());

      socket.addEventListener("open", () => {
        connectionCount += 1;
        retryCount = 0;
        if (connectionCount > 1) refreshFromRest();
      });

      socket.addEventListener("message", () => {
        // WebSocket pouze oznamuje změnu; trvalým zdrojem pravdy zůstává REST.
        refreshFromRest();
      });

      socket.addEventListener("close", () => {
        if (closedByApp) return;
        const delay = Math.min(1_000 * 2 ** retryCount, 10_000);
        retryCount += 1;
        reconnectTimer = setTimeout(connect, delay);
      });
    }

    connect();
    fallbackTimer = setInterval(refreshFromRest, 30_000);

    return () => {
      closedByApp = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (fallbackTimer) clearInterval(fallbackTimer);
      socket?.close();
    };
  }, [refreshFromRest]);
}
