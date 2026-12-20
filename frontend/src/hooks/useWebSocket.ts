import { useEffect, useRef, useState } from 'react';
import { getWsUrl } from '../services/api';

export function useEventWebSocket(room: string | null, onMessage: (data: any) => void) {
  const [connected, setConnected] = useState(false);
  const onMessageRef = useRef(onMessage);
  onMessageRef.current = onMessage;

  useEffect(() => {
    if (!room) return;
    let ws: WebSocket | null = null;
    let retryTimer: number | null = null;
    let pingTimer: number | null = null;
    let startTimer: number | null = null;
    let closedByUser = false;

    const closeSafely = (socket: WebSocket | null) => {
      if (!socket) return;
      socket.onmessage = null;
      socket.onclose = null;
      socket.onerror = null;
      if (socket.readyState === WebSocket.CONNECTING) {
        socket.onopen = () => {
          try {
            socket.close();
          } catch {
            // ignore
          }
        };
      } else if (socket.readyState === WebSocket.OPEN) {
        try {
          socket.close();
        } catch {
          // ignore
        }
      }
    };

    const connect = () => {
      if (closedByUser) return;
      try {
        const socket = new WebSocket(getWsUrl(`/ws/events/${room}`));
        ws = socket;
        socket.onopen = () => {
          if (closedByUser) {
            closeSafely(socket);
            return;
          }
          setConnected(true);
          pingTimer = window.setInterval(() => {
            if (socket.readyState === WebSocket.OPEN) socket.send('ping');
          }, 20000);
        };
        socket.onmessage = (evt) => {
          if (evt.data === 'pong') return;
          try {
            const parsed = JSON.parse(evt.data);
            onMessageRef.current(parsed);
          } catch {
            // ignore non-json
          }
        };
        socket.onclose = () => {
          setConnected(false);
          if (pingTimer) {
            clearInterval(pingTimer);
            pingTimer = null;
          }
          if (!closedByUser) {
            retryTimer = window.setTimeout(connect, 3000);
          }
        };
        socket.onerror = () => {
          // onclose handles reconnect
        };
      } catch {
        if (!closedByUser) {
          retryTimer = window.setTimeout(connect, 3000);
        }
      }
    };

    startTimer = window.setTimeout(connect, 0);

    return () => {
      closedByUser = true;
      if (startTimer) clearTimeout(startTimer);
      if (retryTimer) clearTimeout(retryTimer);
      if (pingTimer) clearInterval(pingTimer);
      closeSafely(ws);
    };
  }, [room]);

  return { connected };
}
