import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Camera, CameraOff, ShieldCheck } from 'lucide-react';
import { apiRequest } from '../services/api';
import { startWebRTCPublisher } from '../services/webrtc';

interface CameraFeedProps {
  sessionId: number;
  pairingToken: string;
  cameraSource: 'primary' | 'secondary';
  consentGiven: boolean;
  onConsentGiven: () => void;
  onAnalysisResult?: (result: any) => void;
  onStatusChange?: (status: string) => void;
}

export const CameraFeed: React.FC<CameraFeedProps> = ({
  sessionId,
  pairingToken,
  cameraSource,
  consentGiven,
  onConsentGiven,
  onAnalysisResult,
  onStatusChange,
}) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const stopPublisherRef = useRef<(() => void) | null>(null);
  const onAnalysisResultRef = useRef(onAnalysisResult);
  onAnalysisResultRef.current = onAnalysisResult;

  const [active, setActive] = useState(false);
  const [error, setError] = useState('');
  const [engineStatus, setEngineStatus] = useState('Idle');

  const cleanupMediaAndSignaling = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => {
      t.onended = null;
      t.stop();
    });
    streamRef.current = null;
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    stopPublisherRef.current?.();
    stopPublisherRef.current = null;
  }, []);

  const stopCamera = useCallback(async () => {
    setActive(false);
    setEngineStatus('Disconnected');
    onStatusChange?.('disconnected');
    try {
      await apiRequest(`/api/cameras/session/${sessionId}/heartbeat`, {
        method: 'POST',
        body: JSON.stringify({ camera_source: cameraSource, status: 'disconnected' }),
      });
    } catch {
      // ignore
    }
    cleanupMediaAndSignaling();
  }, [cameraSource, cleanupMediaAndSignaling, onStatusChange, sessionId]);

  const startCamera = async () => {
    setError('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('Camera access requires HTTPS or localhost in this browser.');
      return;
    }

    let stream: MediaStream | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        videoRef.current.play().catch(() => {});
      }

      stream.getVideoTracks().forEach((track) => {
        track.onended = () => {
          stopCamera();
        };
      });

      await apiRequest(`/api/cameras/session/${sessionId}/heartbeat`, {
        method: 'POST',
        body: JSON.stringify({ camera_source: cameraSource, status: 'connected' }),
      });

      setActive(true);
      onStatusChange?.('connected');

      if (pairingToken) {
        stopPublisherRef.current?.();
        stopPublisherRef.current = startWebRTCPublisher({
          channelKey: `${pairingToken}_${cameraSource}`,
          stream,
          onError: (msg) => setError(msg),
        });
      }
    } catch (err: any) {
      if (stream) {
        stream.getTracks().forEach((t) => t.stop());
      }
      cleanupMediaAndSignaling();
      setError(err?.message || 'Camera permission denied or no webcam device found.');
      setActive(false);
    }
  };

  // Periodically send heartbeat while camera is active
  useEffect(() => {
    if (!active) return;
    const heartbeatTimer = window.setInterval(() => {
      apiRequest(`/api/cameras/session/${sessionId}/heartbeat`, {
        method: 'POST',
        body: JSON.stringify({ camera_source: cameraSource, status: 'connected' }),
      }).catch(() => {});
    }, 15000);
    return () => clearInterval(heartbeatTimer);
  }, [active, sessionId, cameraSource]);

  // Periodically send frame to backend OpenCV engine when active & consented
  useEffect(() => {
    if (!active || !consentGiven) return;

    let cancelled = false;
    let inFlight = false;

    const analyzeCurrentFrame = async () => {
      if (cancelled || inFlight || !videoRef.current || !canvasRef.current) return;
      const canvas = canvasRef.current;
      const video = videoRef.current;
      if (video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA || video.videoWidth === 0 || video.videoHeight === 0) {
        return;
      }

      const targetWidth = Math.min(video.videoWidth, 640);
      const targetHeight = Math.max(1, Math.round((video.videoHeight / video.videoWidth) * targetWidth));
      canvas.width = targetWidth;
      canvas.height = targetHeight;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.drawImage(video, 0, 0, targetWidth, targetHeight);
      const dataUrl = canvas.toDataURL('image/jpeg', 0.85);

      inFlight = true;
      try {
        const res = await apiRequest('/api/proctoring/analyze-frame', {
          method: 'POST',
          body: JSON.stringify({
            session_id: sessionId,
            camera_source: cameraSource,
            frame_base64: dataUrl,
          }),
        });
        if (cancelled) return;
        if (res.diagnostics?.error) {
          console.error('[VivaGuard CV] Detection error:', res.diagnostics.error);
          setEngineStatus(`CV Error: ${res.diagnostics.error}`);
        } else {
          const count = Number(res.faces_detected ?? 0);
          setEngineStatus(`${res.engine_used} (${count} ${count === 1 ? 'face' : 'faces'})`);
        }
        onAnalysisResultRef.current?.(res);
      } catch (err: any) {
        if (!cancelled) {
          console.warn('[VivaGuard CV] Frame analysis request failed:', err?.message || err);
          setEngineStatus(`CV Error: ${err?.message || 'Analysis request failed'}`);
        }
      } finally {
        inFlight = false;
      }
    };

    const initialTimer = window.setTimeout(analyzeCurrentFrame, 1500);
    const timer = window.setInterval(analyzeCurrentFrame, 5000);
    return () => {
      cancelled = true;
      clearTimeout(initialTimer);
      clearInterval(timer);
    };
  }, [active, consentGiven, sessionId, cameraSource]);

  useEffect(() => {
    return () => {
      cleanupMediaAndSignaling();
      setActive(false);
    };
  }, [cleanupMediaAndSignaling, sessionId, pairingToken]);

  const giveConsent = async () => {
    setError('');
    try {
      await apiRequest(`/api/cameras/session/${sessionId}/consent`, {
        method: 'POST',
        body: JSON.stringify({ camera_source: cameraSource, consent_given: true }),
      });
      onConsentGiven();
    } catch (err: any) {
      setError(err?.message || 'Failed to record camera consent.');
    }
  };

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#0F172A]">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h4 className="text-sm font-semibold text-slate-900 dark:text-white">
            {cameraSource === 'primary' ? 'Primary Webcam (Front)' : 'Secondary Camera'}
          </h4>
          <p className="text-xs text-slate-400">CV Engine: {engineStatus}</p>
        </div>
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
            active ? 'bg-emerald-500/10 text-emerald-400' : 'bg-slate-700 text-slate-300'
          }`}
        >
          {active ? 'Live' : 'Offline'}
        </span>
      </div>

      {!consentGiven ? (
        <div className="rounded-xl border border-blue-500/30 bg-blue-500/5 p-4 text-xs text-slate-300">
          <p className="mb-3 font-medium text-slate-200">
            Privacy Consent: VivaGuard analyzes live frames for face presence without saving raw video recordings by default.
          </p>
          <button
            onClick={giveConsent}
            className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-500"
          >
            <ShieldCheck className="h-4 w-4" /> I Consent & Enable Camera
          </button>
        </div>
      ) : (
        <>
          <div className="relative overflow-hidden rounded-xl bg-slate-950 aspect-video">
            <video ref={videoRef} autoPlay playsInline muted className="h-full w-full object-cover" />
            {!active && (
              <div className="absolute inset-0 flex flex-col items-center justify-center text-slate-400">
                <CameraOff className="mb-2 h-8 w-8" />
                <p className="text-xs">Camera stream inactive</p>
              </div>
            )}
          </div>
          <canvas ref={canvasRef} className="hidden" />
          {error && <p className="mt-2 text-xs text-amber-400">{error}</p>}
          <div className="mt-3 flex gap-2">
            {!active ? (
              <button
                onClick={startCamera}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-500"
              >
                <Camera className="h-4 w-4" /> Connect Webcam
              </button>
            ) : (
              <button
                onClick={stopCamera}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-rose-600 px-3 py-2 text-xs font-semibold text-white hover:bg-rose-500"
              >
                <CameraOff className="h-4 w-4" /> Disconnect
              </button>
            )}
          </div>
        </>
      )}
    </div>
  );
};
