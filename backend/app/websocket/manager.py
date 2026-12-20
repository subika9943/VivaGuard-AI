from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Set, Tuple
import uuid
from fastapi import WebSocket


class ConnectionManager:
    """Manages real-time event broadcasts and WebRTC signaling rooms."""

    def __init__(self) -> None:
        self.event_rooms: Dict[str, Set[WebSocket]] = defaultdict(set)
        self.signaling_rooms: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    async def connect_events(self, room: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self.event_rooms[room].add(websocket)

    def disconnect_events(self, room: str, websocket: WebSocket) -> None:
        self.event_rooms[room].discard(websocket)

    async def broadcast_event(self, room: str, payload: Dict[str, Any]) -> None:
        message = {
            **payload,
            "timestamp": payload.get("timestamp") or datetime.now(timezone.utc).isoformat(),
        }
        dead: List[WebSocket] = []
        for ws in list(self.event_rooms.get(room, set())):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.event_rooms[room].discard(ws)

        # Mirror session events to global room as well so Admin/Examiner overview receives them
        if room != "global":
            dead_global: List[WebSocket] = []
            for ws in list(self.event_rooms.get("global", set())):
                try:
                    await ws.send_json(message)
                except Exception:
                    dead_global.append(ws)
            for ws in dead_global:
                self.event_rooms["global"].discard(ws)

    async def connect_signaling(self, pairing_token: str, websocket: WebSocket, peer_role: str) -> str:
        await websocket.accept()
        peer_id = str(uuid.uuid4())
        existing = [
            {"peer_id": p["peer_id"], "peer_role": p["role"]}
            for p in self.signaling_rooms.get(pairing_token, [])
        ]
        self.signaling_rooms[pairing_token].append(
            {"ws": websocket, "role": peer_role, "peer_id": peer_id}
        )
        await websocket.send_json(
            {"type": "room_peers", "self_peer_id": peer_id, "peers": existing}
        )
        await self.relay_signal(
            pairing_token,
            sender=websocket,
            data={"type": "peer_joined", "peer_role": peer_role, "peer_id": peer_id},
        )
        return peer_id

    def disconnect_signaling(
        self, pairing_token: str, websocket: WebSocket
    ) -> Tuple[str, str, List[str]]:
        peers = self.signaling_rooms.get(pairing_token, [])
        removed_role = "unknown"
        removed_peer_id = ""
        remaining = []
        for p in peers:
            if p["ws"] is websocket:
                removed_role = p["role"]
                removed_peer_id = p.get("peer_id", "")
            else:
                remaining.append(p)
        if remaining:
            self.signaling_rooms[pairing_token] = remaining
        else:
            self.signaling_rooms.pop(pairing_token, None)
        return removed_role, removed_peer_id, [p["role"] for p in remaining]

    async def relay_signal(self, pairing_token: str, sender: WebSocket, data: Dict[str, Any]) -> None:
        peers = list(self.signaling_rooms.get(pairing_token, []))
        target_peer_id = data.get("target_peer_id")
        dead = []
        for peer in peers:
            ws = peer["ws"]
            if ws is sender:
                continue
            if target_peer_id and peer.get("peer_id") != target_peer_id:
                continue
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        if dead:
            remaining = [
                p for p in self.signaling_rooms.get(pairing_token, []) if p["ws"] not in dead
            ]
            if remaining:
                self.signaling_rooms[pairing_token] = remaining
            else:
                self.signaling_rooms.pop(pairing_token, None)


ws_manager = ConnectionManager()
