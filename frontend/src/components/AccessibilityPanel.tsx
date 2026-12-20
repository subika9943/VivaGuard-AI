import React from 'react';
import { Accessibility, CheckCircle2 } from 'lucide-react';
import { AccessibilityConfig } from '../types';

interface Props {
  config: AccessibilityConfig;
  onChange: (updated: AccessibilityConfig) => void;
  onSave: () => void;
  saving?: boolean;
  isExaminer?: boolean;
}

export const AccessibilityPanel: React.FC<Props> = ({
  config,
  onChange,
  onSave,
  saving = false,
  isExaminer = false,
}) => {
  const toggle = (key: keyof AccessibilityConfig) => {
    onChange({ ...config, [key]: !config[key] });
  };

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#0F172A]">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Accessibility className="h-5 w-5 text-blue-400" />
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Accessibility & Inclusive Proctoring Settings
            </h3>
            <p className="text-xs text-slate-400">
              Exempted behaviors never generate suspicious alerts while essential checks remain active.
            </p>
          </div>
        </div>
        <span
          className={`rounded-full px-3 py-1 text-xs font-semibold capitalize ${
            config.approval_status === 'approved'
              ? 'bg-emerald-500/10 text-emerald-400'
              : config.approval_status === 'pending'
              ? 'bg-amber-500/10 text-amber-400'
              : 'bg-rose-500/10 text-rose-400'
          }`}
        >
          Status: {config.approval_status}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {[
          { key: 'eye_contact_exemption' as const, label: 'Eye-Contact Detection Exemption', desc: 'Do not flag off-screen gaze differences' },
          { key: 'head_movement_exemption' as const, label: 'Head Movement Exemption', desc: 'Allow adaptive posture and head shifts' },
          { key: 'large_font_mode' as const, label: 'Large Font Mode', desc: 'Increase base typography across exam UI' },
          { key: 'high_contrast_mode' as const, label: 'High Contrast & Focus Rings', desc: 'Boost contrast & keyboard focus indicators' },
          { key: 'screen_reader_optimized' as const, label: 'Screen Reader Labels', desc: 'Enhanced ARIA live regions for questions' },
          { key: 'keyboard_nav_enhanced' as const, label: 'Keyboard Navigation Mode', desc: 'Full shortcut & tab-order support' },
        ].map((item) => (
          <label
            key={item.key}
            className="flex cursor-pointer items-start justify-between gap-3 rounded-xl border border-slate-200 p-3 hover:border-blue-500/40 dark:border-slate-800 dark:bg-slate-900/50"
          >
            <div>
              <p className="text-sm font-medium text-slate-900 dark:text-white">{item.label}</p>
              <p className="text-xs text-slate-400">{item.desc}</p>
            </div>
            <input
              type="checkbox"
              checked={Boolean(config[item.key])}
              onChange={() => toggle(item.key)}
              className="mt-1 h-4 w-4 rounded border-slate-600 text-blue-600"
            />
          </label>
        ))}
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-400">Extra Examination Time (minutes)</label>
          <input
            type="number"
            min={0}
            max={120}
            value={config.extra_time_minutes}
            onChange={(e) => onChange({ ...config, extra_time_minutes: Number(e.target.value) })}
            className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-400">Accommodation Notes</label>
          <input
            value={config.accommodation_notes}
            onChange={(e) => onChange({ ...config, accommodation_notes: e.target.value })}
            placeholder="Describe accommodation requirement..."
            className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          />
        </div>
      </div>

      <div className="mt-4 flex justify-end gap-2">
        <button
          onClick={onSave}
          disabled={saving}
          className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
        >
          <CheckCircle2 className="h-4 w-4" />
          {saving ? 'Saving...' : isExaminer ? 'Approve & Save Accommodation' : 'Save Accessibility Settings'}
        </button>
      </div>
    </div>
  );
};
