import React, { useEffect, useRef, useState } from 'react';
import { Monitor, Smartphone, VideoOff } from 'lucide-react';
import { startWebRTCViewer } from '../services/webrtc';

interface DualCameraMonitorProps {
  studentName: string;
  pairingToken: string;
  primaryStatus: string;
  secondaryStatus: string;
  disconnectionCount: number;
}

const RemoteWebRTCView: React.FC<{ channelKey: string; label: string; status: string; icon: React.ReactNode }> = ({
  channelKey,
  label,
  status,
  icon,
}) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [streamConnected, setStreamConnected] = useState(false);

  useEffect(() => {
    if (!channelKey) {
      setStreamConnected(false);
      if (videoRef.current) videoRef.current.srcObject = null;
      return;
    }

    return startWebRTCViewer({
      channelKey,
      onStream: (mediaStream) => {
        if (videoRef.current) {
          videoRef.current.srcObject = mediaStream;
          if (mediaStream) {
            videoRef.current.play().catch(() => {});
          }
        }
      },
      onConnectionChange: (connected) => {
        setStreamConnected(connected);
      },
    });
  }, [channelKey]);

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
      <div className="mb-2 flex items-center justify-between text-xs">
        <span className="flex items-center gap-1.5 font-medium text-slate-200">
          {icon} {label}
        </span>
        <span
          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
            streamConnected || status === 'connected'
              ? 'bg-emerald-500/15 text-emerald-400'
              : 'bg-slate-800 text-slate-400'
          }`}
        >
          {streamConnected ? 'WebRTC Live' : status}
        </span>
      </div>
      <div className="relative aspect-video overflow-hidden rounded-lg bg-slate-900">
        <video ref={videoRef} autoPlay playsInline muted className="h-full w-full object-cover" />
        {!streamConnected && (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-slate-500">
            <VideoOff className="mb-1 h-6 w-6" />
            <span className="text-[11px]">Awaiting WebRTC stream ({status})</span>
          </div>
        )}
      </div>
    </div>
  );
};

export const DualCameraMonitor: React.FC<DualCameraMonitorProps> = ({
  studentName,
  pairingToken,
  primaryStatus,
  secondaryStatus,
  disconnectionCount,
}) => {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#0F172A]">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h4 className="text-sm font-bold text-slate-900 dark:text-white">{studentName}</h4>
          <p className="text-xs text-slate-400">360° Dual-Camera WebRTC View • Drops: {disconnectionCount}</p>
        </div>
        <span className="rounded-lg bg-blue-500/10 px-2.5 py-1 font-mono text-[11px] text-blue-400">
          Token: {pairingToken.slice(0, 10)}...
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <RemoteWebRTCView
          channelKey={pairingToken ? `${pairingToken}_primary` : ''}
          label="Primary Webcam"
          status={primaryStatus}
          icon={<Monitor className="h-3.5 w-3.5 text-blue-400" />}
        />
        <RemoteWebRTCView
          channelKey={pairingToken ? `${pairingToken}_secondary` : ''}
          label="Secondary Mobile Room View"
          status={secondaryStatus}
          icon={<Smartphone className="h-3.5 w-3.5 text-indigo-400" />}
        />
      </div>
    </div>
  );
};
