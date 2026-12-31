/**
 * Authenticated WebSocket client for /v1/realtime/ws with exponential backoff,
 * heartbeat ping/pong, as_of staleness tracking (PM-8), and clean unmount teardown.
 */
import { getAccessToken } from "./client";

export type WsConnectionState = "connecting" | "live" | "reconnecting" | "offline";

export interface RealtimeMessage {
  type: string;
  channel?: string;
  data?: Record<string, unknown>;
  as_of?: string;
}

export interface RealtimeClientOptions {
  channels: string[];
  onMessage: (msg: RealtimeMessage) => void;
  onStateChange: (state: WsConnectionState, asOf?: string) => void;
  onUnauthorized?: () => void;
}

const WS_BASE =
  (import.meta.env.VITE_WS_BASE_URL as string | undefined)?.replace(/\/+$/, "") ||
  "ws://localhost:8000";

export function connectRealtime(options: RealtimeClientOptions): () => void {
  let ws: WebSocket | null = null;
  let closedByCaller = false;
  let attempt = 0;
  let reconnectTimer: number | null = null;
  let heartbeatTimer: number | null = null;

  function clearTimers(): void {
    if (reconnectTimer !== null) {
      window.clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    if (heartbeatTimer !== null) {
      window.clearInterval(heartbeatTimer);
      heartbeatTimer = null;
    }
  }

  function open(): void {
    if (closedByCaller) return;
    const token = getAccessToken();
    if (!token || options.channels.length === 0) {
      options.onStateChange("offline");
      return;
    }

    options.onStateChange(attempt === 0 ? "connecting" : "reconnecting");
    const params = new URLSearchParams({
      channels: options.channels.join(","),
    });
    // Send JWT strictly in the first WebSocket frame (never in URL query params)
    ws = new WebSocket(`${WS_BASE}/v1/realtime/ws?${params.toString()}`);

    ws.onopen = () => {
      attempt = 0;
      ws?.send(JSON.stringify({ type: "auth", token }));
      options.onStateChange("live", new Date().toISOString());
      heartbeatTimer = window.setInterval(() => {
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }));
        }
      }, 25_000);
    };

    ws.onmessage = (event) => {
      try {
        const parsed = JSON.parse(String(event.data)) as RealtimeMessage;
        if (parsed.as_of) {
          options.onStateChange("live", parsed.as_of);
        }
        options.onMessage(parsed);
      } catch {
        // ignore malformed frames
      }
    };

    ws.onclose = (ev) => {
      clearTimers();
      if (ev.code === 4401) {
        options.onStateChange("offline");
        options.onUnauthorized?.();
        return;
      }
      if (closedByCaller || ev.code === 4400 || ev.code === 4403 || ev.code === 4429) {
        options.onStateChange("offline");
        return;
      }
      attempt += 1;
      const delayMs = Math.min(30_000, 1000 * 2 ** Math.min(attempt, 5));
      options.onStateChange("reconnecting");
      reconnectTimer = window.setTimeout(open, delayMs);
    };

    ws.onerror = () => {
      ws?.close();
    };
  }

  open();

  return () => {
    closedByCaller = true;
    clearTimers();
    if (ws) {
      ws.close();
      ws = null;
    }
  };
}
