
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import {
  Camera,
  CameraOff,
  CheckCircle2,
  ShieldCheck,
  Smartphone,
  RefreshCw,
} from 'lucide-react';
import { apiRequest } from '../services/api';
import { startWebRTCPublisher } from '../services/webrtc';

export const MobileCameraPage: React.FC = () => {
  const { pairingToken } = useParams<{ pairingToken: string }>();

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const stopPublisherRef = useRef<(() => void) | null>(null);

  const [info, setInfo] = useState<any>(null);
  const [error, setError] = useState('');
  const [consent, setConsent] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [facingMode, setFacingMode] = useState<'user' | 'environment'>('environment');
  const [switchingCamera, setSwitchingCamera] = useState(false);
  const [frameStatus, setFrameStatus] = useState('Waiting for frame...');

  // Verify pairing token
  useEffect(() => {
    if (!pairingToken) return;

    apiRequest(`/api/cameras/pair/${pairingToken}`)
      .then((data) => {
        setInfo(data);
        setConsent(Boolean(data.secondary_consent));
      })
      .catch((err) => {
        setError(err?.message || 'Invalid pairing token.');
      });
  }, [pairingToken]);

  // Cleanup camera and WebRTC
  const cleanupMediaAndSignaling = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => {
      track.onended = null;
      track.stop();
    });

    streamRef.current = null;

    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }

    stopPublisherRef.current?.();
    stopPublisherRef.current = null;
  }, []);

  // Stop mobile camera
  const stopMobileStream = useCallback(async () => {
    setStreaming(false);
    setFrameStatus('Camera stopped');

    if (pairingToken) {
      await apiRequest(
        `/api/cameras/pair/${pairingToken}/heartbeat`,
        {
          method: 'POST',
          body: JSON.stringify({
            camera_source: 'secondary',
            status: 'disconnected',
            pairing_token: pairingToken,
          }),
        }
      ).catch(() => {});
    }

    cleanupMediaAndSignaling();
  }, [cleanupMediaAndSignaling, pairingToken]);

  // Give monitoring consent
  const giveConsent = async () => {
    if (!pairingToken) return;

    setError('');

    try {
      await apiRequest(
        `/api/cameras/pair/${pairingToken}/consent`,
        {
          method: 'POST',
          body: JSON.stringify({
            camera_source: 'secondary',
            consent_given: true,
          }),
        }
      );

      setConsent(true);
    } catch (err: any) {
      setError(err?.message || 'Failed to grant monitoring consent.');
    }
  };

  // Start mobile camera
  const startMobileStream = async () => {
    if (!pairingToken) return;

    setError('');
    setFrameStatus('Waiting for frame...');

    if (!navigator.mediaDevices?.getUserMedia) {
      setError('Camera access requires HTTPS or localhost.');
      return;
    }

    let stream: MediaStream | null = null;

    try {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { exact: facingMode } },
          audio: false,
        });
      } catch {
        stream = await navigator.mediaDevices.getUserMedia({
          video: true,
          audio: false,
        });
      }

      streamRef.current = stream;

      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }

      stream.getVideoTracks().forEach((track) => {
        track.onended = () => {
          void stopMobileStream();
        };
      });

      await apiRequest(
        `/api/cameras/pair/${pairingToken}/heartbeat`,
        {
          method: 'POST',
          body: JSON.stringify({
            camera_source: 'secondary',
            status: 'connected',
            pairing_token: pairingToken,
          }),
        }
      );

      setStreaming(true);

      stopPublisherRef.current?.();

      stopPublisherRef.current = startWebRTCPublisher({
        channelKey: `${pairingToken}_secondary`,
        stream,
        onError: (msg) => setError(msg),
      });
    } catch (err: any) {
      stream?.getTracks().forEach((track) => track.stop());
      cleanupMediaAndSignaling();
      setStreaming(false);
      setError(err?.message || 'Unable to access mobile camera.');
    }
  };

  // Switch front / back camera
  const switchCamera = async () => {
    if (!streaming || !pairingToken || switchingCamera) return;

    const nextMode =
      facingMode === 'user' ? 'environment' : 'user';

    let nextStream: MediaStream | null = null;

    setSwitchingCamera(true);
    setError('');

    try {
      try {
        nextStream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { exact: nextMode } },
          audio: false,
        });
      } catch {
        stopPublisherRef.current?.();
        stopPublisherRef.current = null;

        streamRef.current?.getTracks().forEach((track) => track.stop());
        streamRef.current = null;

        nextStream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: nextMode } },
          audio: false,
        });
      }

      stopPublisherRef.current?.();
      stopPublisherRef.current = null;

      const oldStream = streamRef.current;

      if (oldStream && oldStream !== nextStream) {
        oldStream.getTracks().forEach((track) => track.stop());
      }

      streamRef.current = nextStream;

      if (videoRef.current) {
        videoRef.current.srcObject = nextStream;
        await videoRef.current.play();
      }

      nextStream.getVideoTracks().forEach((track) => {
        track.onended = () => {
          void stopMobileStream();
        };
      });

      setFacingMode(nextMode);

      stopPublisherRef.current = startWebRTCPublisher({
        channelKey: `${pairingToken}_secondary`,
        stream: nextStream,
        onError: (msg) => setError(msg),
      });
    } catch (err: any) {
      nextStream?.getTracks().forEach((track) => track.stop());
      cleanupMediaAndSignaling();
      setStreaming(false);
      setError(err?.message || 'Unable to switch camera.');
    } finally {
      setSwitchingCamera(false);
    }
  };

  // Periodic heartbeat while streaming
  useEffect(() => {
    if (!streaming || !pairingToken) return;

    let active = true;

    const sendHeartbeat = async () => {
      if (!active) return;

      try {
        const response = await apiRequest(
          `/api/cameras/pair/${pairingToken}/heartbeat`,
          {
            method: 'POST',
            body: JSON.stringify({
              camera_source: 'secondary',
              status: 'connected',
              pairing_token: pairingToken,
            }),
          }
        );

        console.log(
          '[VivaGuard] Secondary heartbeat success:',
          response
        );
      } catch (err: any) {
        console.error(
          '[VivaGuard] Secondary heartbeat failed:',
          err?.message || err
        );
      }
    };

    void sendHeartbeat();

    const heartbeatTimer = window.setInterval(
      sendHeartbeat,
      5000
    );

    return () => {
      active = false;
      clearInterval(heartbeatTimer);
    };
  }, [streaming, pairingToken]);

  // Periodic real frame analysis
  useEffect(() => {
    if (!streaming || !consent || !pairingToken) return;

    let cancelled = false;
    let inFlight = false;

    const analyzeFrame = async () => {
      if (
        cancelled ||
        inFlight ||
        !videoRef.current ||
        !canvasRef.current
      ) {
        return;
      }

      const video = videoRef.current;
      const canvas = canvasRef.current;

      if (
        video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA ||
        video.videoWidth === 0 ||
        video.videoHeight === 0
      ) {
        return;
      }

      const targetWidth = Math.min(video.videoWidth, 640);

      const targetHeight = Math.max(
        1,
        Math.round(
          (video.videoHeight / video.videoWidth) * targetWidth
        )
      );

      canvas.width = targetWidth;
      canvas.height = targetHeight;

      const ctx = canvas.getContext('2d');

      if (!ctx) return;

      ctx.drawImage(video, 0, 0, targetWidth, targetHeight);

      const dataUrl = canvas.toDataURL('image/jpeg', 0.85);

      inFlight = true;

      try {
        const result = await apiRequest(
          `/api/cameras/pair/${pairingToken}/analyze-frame`,
          {
            method: 'POST',
            body: JSON.stringify({
              frame_base64: dataUrl,
            }),
          }
        );

        if (cancelled) return;

        const decoded = result?.diagnostics?.frame_decoded;
        console.log('[VivaGuard FULL RESPONSE]:', result);

        console.log('[VivaGuard CV] Frame decoded:', decoded);

        setFrameStatus(
          decoded === true
            ? 'Frame decoded: TRUE'
            : 'Frame decoded: FALSE'
        );
      } catch (err: any) {
        if (!cancelled) {
          console.error(
            '[VivaGuard CV] Secondary frame analysis failed:',
            err?.message || err
          );

          setFrameStatus('Frame analysis failed');
        }
      } finally {
        inFlight = false;
      }
    };

    const initialTimer = window.setTimeout(
      analyzeFrame,
      1500
    );

    const timer = window.setInterval(
      analyzeFrame,
      5000
    );

    return () => {
      cancelled = true;
      clearTimeout(initialTimer);
      clearInterval(timer);
    };
  }, [streaming, consent, pairingToken]);

  // Component cleanup
  useEffect(() => {
    return () => {
      cleanupMediaAndSignaling();
    };
  }, [cleanupMediaAndSignaling]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#060B16] p-4 text-slate-100">
      <div className="w-full max-w-md rounded-3xl border border-slate-800 bg-[#0F172A] p-6 shadow-2xl">

        <div className="mb-4 flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600/20 text-blue-400">
            <Smartphone className="h-5 w-5" />
          </div>

          <div>
            <h1 className="text-base font-bold">
              Secondary Room-Angle Camera
            </h1>

            <p className="text-xs text-slate-400">
              {info
                ? `${info.student_name} • ${info.session_title}`
                : 'Verifying pairing session...'}
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-4 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
            {error}
          </div>
        )}

        {info && !consent && (
          <div className="rounded-2xl border border-blue-500/30 bg-blue-500/5 p-4 text-xs">
            <p className="mb-3 text-slate-300">
              Position your phone to show a clear side-angle view
              of your desk and workspace. Video streams securely
              via WebRTC without saving recordings by default.
            </p>

            <button
              onClick={giveConsent}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 py-2.5 font-semibold text-white hover:bg-blue-500"
            >
              <ShieldCheck className="h-4 w-4" />
              Grant Monitoring Consent
            </button>
          </div>
        )}

        {info && consent && (
          <div className="space-y-4">

            <div className="relative aspect-video overflow-hidden rounded-2xl bg-slate-950">
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                className="h-full w-full object-cover"
              />

              {!streaming && (
                <div className="absolute inset-0 flex flex-col items-center justify-center text-slate-500">
                  <CameraOff className="mb-2 h-8 w-8" />
                  <span className="text-xs">
                    Ready to stream secondary view
                  </span>
                </div>
              )}
            </div>

            <canvas ref={canvasRef} className="hidden" />

            {streaming ? (
              <div className="space-y-3">

                <div className="rounded-xl bg-emerald-500/10 py-2 text-center text-xs font-semibold text-emerald-400">
                  <div className="flex items-center justify-center gap-2">
                    <CheckCircle2 className="h-4 w-4" />
                    Streaming Live to Examiner Dashboard
                  </div>

                  <div className="mt-1 text-yellow-400">
                    {frameStatus}
                  </div>
                </div>

                <button
                  onClick={switchCamera}
                  disabled={switchingCamera}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 py-2.5 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
                >
                  <RefreshCw className="h-4 w-4" />
                  {switchingCamera
                    ? 'Switching Camera...'
                    : `Switch to ${
                        facingMode === 'user' ? 'Back' : 'Front'
                      } Camera`}
                </button>

                <button
                  onClick={stopMobileStream}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-rose-600 py-2.5 text-sm font-semibold text-white"
                >
                  <CameraOff className="h-4 w-4" />
                  Stop Mobile Camera
                </button>
              </div>
            ) : (
              <button
                onClick={startMobileStream}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 py-2.5 text-sm font-semibold text-white hover:bg-blue-500"
              >
                <Camera className="h-4 w-4" />
                Start Side-Angle Stream
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
