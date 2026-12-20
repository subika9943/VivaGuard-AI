import React from 'react';
import { Copy, ExternalLink, QrCode, Smartphone, X } from 'lucide-react';

interface Props {
  open: boolean;
  onClose: () => void;
  qrDataUrl: string;
  pairUrl: string;
  secondaryStatus: string;
}

export const QRCodeModal: React.FC<Props> = ({ open, onClose, qrDataUrl, pairUrl, secondaryStatus }) => {
  if (!open) return null;

  const copyLink = async () => {
    await navigator.clipboard.writeText(pairUrl);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-[#0F172A] p-6 text-slate-100 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <QrCode className="h-5 w-5 text-blue-400" />
            <h3 className="text-base font-bold">Pair Secondary Mobile Camera</h3>
          </div>
          <button onClick={onClose} aria-label="Close QR Modal" className="rounded-lg p-1 text-slate-400 hover:bg-slate-800">
            <X className="h-5 w-5" />
          </button>
        </div>

        <p className="mb-4 text-xs text-slate-300">
          Scan this QR code with your smartphone camera to stream a side-angle room view via WebRTC.
          No app installation required.
        </p>

        <div className="flex flex-col items-center rounded-2xl bg-white p-4">
          {qrDataUrl ? (
            <img src={qrDataUrl} alt="Mobile Camera Pairing QR Code" className="h-52 w-52" />
          ) : (
            <div className="flex h-52 w-52 items-center justify-center text-slate-500">Generating QR...</div>
          )}
        </div>

        <div className="mt-4 flex items-center justify-between rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs">
          <span className="flex items-center gap-2 text-slate-300">
            <Smartphone className="h-4 w-4 text-blue-400" /> Mobile Status:
          </span>
          <span
            className={`font-semibold uppercase ${
              secondaryStatus === 'connected' ? 'text-emerald-400' : 'text-amber-400'
            }`}
          >
            {secondaryStatus}
          </span>
        </div>

        <div className="mt-3 flex gap-2">
          <button
            onClick={copyLink}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium hover:bg-slate-700"
          >
            <Copy className="h-3.5 w-3.5" /> Copy Pairing URL
          </button>
          <a
            href={pairUrl}
            target="_blank"
            rel="noreferrer"
            className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-blue-600 px-3 py-2 text-xs font-medium text-white hover:bg-blue-500"
          >
            <ExternalLink className="h-3.5 w-3.5" /> Open Mobile Page
          </a>
        </div>
      </div>
    </div>
  );
};
