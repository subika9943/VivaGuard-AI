
import { getWsUrl } from './api';

export const WEBRTC_CONFIG: RTCConfiguration = {
  iceServers: [
    { urls: 'stun:stun.l.google.com:19302' },
    { urls: 'stun:stun1.l.google.com:19302' },
  ],
};

interface PeerEntry {
  pc: RTCPeerConnection;
  pendingCandidates: RTCIceCandidateInit[];
}

function closeSocketSafely(ws: WebSocket | null) {
  if (!ws) return;

  ws.onmessage = null;
  ws.onclose = null;
  ws.onerror = null;

  if (ws.readyState === WebSocket.CONNECTING) {
    ws.onopen = () => {
      try {
        ws.close();
      } catch {
        // Ignore
      }
    };
  } else if (ws.readyState === WebSocket.OPEN) {
    try {
      ws.close();
    } catch {
      // Ignore
    }
  }
}

async function flushIceCandidates(
  pc: RTCPeerConnection,
  queue: RTCIceCandidateInit[]
) {
  while (queue.length > 0) {
    const candidate = queue.shift();
    if (!candidate) continue;

    try {
      await pc.addIceCandidate(new RTCIceCandidate(candidate));
    } catch {
      // Ignore stale ICE candidates
    }
  }
}

export function startWebRTCPublisher(options: {
  channelKey: string;
  stream: MediaStream;
  onError?: (msg: string) => void;
}): () => void {
  const { channelKey, stream, onError } = options;

  let stopped = false;
  let ws: WebSocket | null = null;
  let pingTimer: number | null = null;
  let retryTimer: number | null = null;
  let startTimer: number | null = null;

  const peers = new Map<string, PeerEntry>();

  const closePeer = (peerId: string) => {
    const existing = peers.get(peerId);

    if (existing) {
      try {
        existing.pc.close();
      } catch {
        // Ignore
      }

      peers.delete(peerId);
    }
  };

  const closeAllPeers = () => {
    for (const peerId of Array.from(peers.keys())) {
      closePeer(peerId);
    }
  };

  const createOfferForPeer = async (targetPeerId: string) => {
    const socket = ws;

    if (
      stopped ||
      !socket ||
      socket.readyState !== WebSocket.OPEN
    ) {
      return;
    }

    closePeer(targetPeerId);

    const pc = new RTCPeerConnection(WEBRTC_CONFIG);

    const entry: PeerEntry = {
      pc,
      pendingCandidates: [],
    };

    peers.set(targetPeerId, entry);

    stream.getTracks().forEach((track) => {
      pc.addTrack(track, stream);
    });

    pc.onicecandidate = (evt) => {
      if (
        evt.candidate &&
        ws === socket &&
        socket.readyState === WebSocket.OPEN
      ) {
        socket.send(
          JSON.stringify({
            type: 'ice',
            candidate: evt.candidate,
            ...(targetPeerId !== 'default'
              ? { target_peer_id: targetPeerId }
              : {}),
          })
        );
      }
    };

    pc.onconnectionstatechange = () => {
      if (
        pc.connectionState === 'failed' ||
        pc.connectionState === 'closed'
      ) {
        if (peers.get(targetPeerId)?.pc === pc) {
          closePeer(targetPeerId);
        }
      }
    };

    try {
      const offer = await pc.createOffer();

      if (stopped || peers.get(targetPeerId)?.pc !== pc) return;

      await pc.setLocalDescription(offer);

      if (
        !stopped &&
        ws === socket &&
        socket.readyState === WebSocket.OPEN &&
        pc.localDescription
      ) {
        socket.send(
          JSON.stringify({
            type: 'offer',
            sdp: pc.localDescription,
            ...(targetPeerId !== 'default'
              ? { target_peer_id: targetPeerId }
              : {}),
          })
        );
      }
    } catch (err: any) {
      onError?.(err?.message || 'Failed to create WebRTC offer.');
    }
  };

  const connect = () => {
    if (stopped) return;

    if (ws && (
      ws.readyState === WebSocket.CONNECTING ||
      ws.readyState === WebSocket.OPEN
    )) {
      return;
    }

    try {
      const socket = new WebSocket(
        getWsUrl(`/ws/signaling/${channelKey}?peer_role=student`)
      );

      ws = socket;

      socket.onopen = () => {
        if (stopped || ws !== socket) {
          closeSocketSafely(socket);
          return;
        }

        if (pingTimer !== null) {
          clearInterval(pingTimer);
        }

        pingTimer = window.setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send('ping');
          }
        }, 20000);
      };

      socket.onmessage = async (evt) => {
        if (stopped || ws !== socket || evt.data === 'pong') return;

        let data: any;

        try {
          data = JSON.parse(evt.data);
        } catch {
          return;
        }

        if (data.type === 'room_peers' && Array.isArray(data.peers)) {
          const viewers = data.peers.filter(
            (p: any) => p.peer_role === 'examiner' && p.peer_id
          );

          for (const viewer of viewers) {
            await createOfferForPeer(viewer.peer_id);
          }
        } else if (
          data.type === 'peer_joined' &&
          data.peer_role === 'examiner'
        ) {
          await createOfferForPeer(data.peer_id || 'default');
        } else if (data.type === 'answer' && data.sdp) {
          const peerId = data.sender_id || 'default';
          const entry = peers.get(peerId) || peers.get('default');

          if (!entry) return;

          try {
            if (entry.pc.signalingState === 'have-local-offer') {
              await entry.pc.setRemoteDescription(
                new RTCSessionDescription(data.sdp)
              );

              await flushIceCandidates(
                entry.pc,
                entry.pendingCandidates
              );
            }
          } catch {
            // Ignore mismatched answer
          }
        } else if (data.type === 'ice' && data.candidate) {
          const peerId = data.sender_id || 'default';
          const entry = peers.get(peerId) || peers.get('default');

          if (!entry) return;

          if (!entry.pc.remoteDescription) {
            entry.pendingCandidates.push(data.candidate);
          } else {
            try {
              await entry.pc.addIceCandidate(
                new RTCIceCandidate(data.candidate)
              );
            } catch {
              // Ignore stale ICE candidate
            }
          }
        } else if (
          data.type === 'peer_left' &&
          data.peer_role === 'examiner'
        ) {
          if (data.peer_id) {
            closePeer(data.peer_id);
          } else {
            closePeer('default');
          }
        }
      };

      socket.onclose = () => {
        if (ws === socket) {
          ws = null;
        }

        if (pingTimer !== null) {
          clearInterval(pingTimer);
          pingTimer = null;
        }

        closeAllPeers();

        if (!stopped && retryTimer === null) {
          retryTimer = window.setTimeout(() => {
            retryTimer = null;
            connect();
          }, 2000);
        }
      };

      socket.onerror = () => {
        // onclose handles cleanup and reconnect
      };
    } catch {
      if (!stopped && retryTimer === null) {
        retryTimer = window.setTimeout(() => {
          retryTimer = null;
          connect();
        }, 2000);
      }
    }
  };

  startTimer = window.setTimeout(connect, 0);

  return () => {
    stopped = true;

    if (startTimer !== null) clearTimeout(startTimer);
    if (retryTimer !== null) clearTimeout(retryTimer);
    if (pingTimer !== null) clearInterval(pingTimer);

    closeAllPeers();
    closeSocketSafely(ws);
    ws = null;
  };
}

export function startWebRTCViewer(options: {
  channelKey: string;
  onStream: (stream: MediaStream | null) => void;
  onConnectionChange?: (connected: boolean) => void;
}): () => void {
  const { channelKey, onStream, onConnectionChange } = options;

  let stopped = false;
  let ws: WebSocket | null = null;
  let pc: RTCPeerConnection | null = null;
  let pendingCandidates: RTCIceCandidateInit[] = [];
  let currentSenderId: string | null = null;

  let pingTimer: number | null = null;
  let retryTimer: number | null = null;
  let startTimer: number | null = null;

  const resetPeer = () => {
    if (pc) {
      try {
        pc.close();
      } catch {
        // Ignore
      }

      pc = null;
    }

    pendingCandidates = [];
    currentSenderId = null;

    onStream(null);
    onConnectionChange?.(false);
  };

  const connect = () => {
    if (stopped) return;

    if (ws && (
      ws.readyState === WebSocket.CONNECTING ||
      ws.readyState === WebSocket.OPEN
    )) {
      return;
    }

    try {
      const socket = new WebSocket(
        getWsUrl(`/ws/signaling/${channelKey}?peer_role=examiner`)
      );

      ws = socket;

      socket.onopen = () => {
        if (stopped || ws !== socket) {
          closeSocketSafely(socket);
          return;
        }

        if (pingTimer !== null) {
          clearInterval(pingTimer);
        }

        pingTimer = window.setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send('ping');
          }
        }, 20000);
      };

      socket.onmessage = async (evt) => {
        if (stopped || ws !== socket || evt.data === 'pong') return;

        let data: any;

        try {
          data = JSON.parse(evt.data);
        } catch {
          return;
        }

        if (data.type === 'offer' && data.sdp) {
          if (pc) {
            try {
              pc.close();
            } catch {
              // Ignore
            }
          }

          pendingCandidates = [];
          currentSenderId = data.sender_id || null;

          const peer = new RTCPeerConnection(WEBRTC_CONFIG);
          pc = peer;

          peer.ontrack = (trackEvt) => {
            if (stopped || pc !== peer) return;

            const mediaStream =
              trackEvt.streams && trackEvt.streams[0]
                ? trackEvt.streams[0]
                : new MediaStream([trackEvt.track]);

            onStream(mediaStream);
            onConnectionChange?.(true);

            trackEvt.track.onended = () => {
              if (pc === peer) {
                onConnectionChange?.(false);
              }
            };
          };

          peer.onconnectionstatechange = () => {
            if (pc !== peer) return;

            if (peer.connectionState === 'connected') {
              onConnectionChange?.(true);
            } else if (
              peer.connectionState === 'failed' ||
              peer.connectionState === 'closed'
            ) {
              onConnectionChange?.(false);
            }
          };

          peer.onicecandidate = (iceEvt) => {
            if (
              iceEvt.candidate &&
              ws === socket &&
              socket.readyState === WebSocket.OPEN
            ) {
              socket.send(
                JSON.stringify({
                  type: 'ice',
                  candidate: iceEvt.candidate,
                  ...(currentSenderId
                    ? { target_peer_id: currentSenderId }
                    : {}),
                })
              );
            }
          };

          try {
            await peer.setRemoteDescription(
              new RTCSessionDescription(data.sdp)
            );

            if (stopped || pc !== peer) return;

            await flushIceCandidates(peer, pendingCandidates);

            const answer = await peer.createAnswer();

            if (stopped || pc !== peer) return;

            await peer.setLocalDescription(answer);

            if (
              !stopped &&
              ws === socket &&
              socket.readyState === WebSocket.OPEN &&
              peer.localDescription
            ) {
              socket.send(
                JSON.stringify({
                  type: 'answer',
                  sdp: peer.localDescription,
                  ...(currentSenderId
                    ? { target_peer_id: currentSenderId }
                    : {}),
                })
              );
            }
          } catch {
            // Ignore negotiation error if peer was superseded
          }
        } else if (data.type === 'ice' && data.candidate) {
          if (!pc || !pc.remoteDescription) {
            pendingCandidates.push(data.candidate);
          } else {
            try {
              await pc.addIceCandidate(
                new RTCIceCandidate(data.candidate)
              );
            } catch {
              // Ignore stale ICE candidate
            }
          }
        } else if (data.type === 'peer_left') {
          if (
            data.peer_role === 'student' ||
            !data.peer_role
          ) {
            if (
              !currentSenderId ||
              !data.peer_id ||
              data.peer_id === currentSenderId
            ) {
              resetPeer();
            }
          }
        }
      };

      socket.onclose = () => {
        if (ws === socket) {
          ws = null;
        }

        if (pingTimer !== null) {
          clearInterval(pingTimer);
          pingTimer = null;
        }

        resetPeer();

        if (!stopped && retryTimer === null) {
          retryTimer = window.setTimeout(() => {
            retryTimer = null;
            connect();
          }, 2000);
        }
      };

      socket.onerror = () => {
        // onclose handles cleanup and reconnect
      };
    } catch {
      if (!stopped && retryTimer === null) {
        retryTimer = window.setTimeout(() => {
          retryTimer = null;
          connect();
        }, 2000);
      }
    }
  };

  startTimer = window.setTimeout(connect, 0);

  return () => {
    stopped = true;

    if (startTimer !== null) clearTimeout(startTimer);
    if (retryTimer !== null) clearTimeout(retryTimer);
    if (pingTimer !== null) clearInterval(pingTimer);

    resetPeer();
    closeSocketSafely(ws);
    ws = null;
  };
}
