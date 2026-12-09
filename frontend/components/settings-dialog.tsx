'use client'

import { useEffect, useRef } from 'react'
import { X } from 'lucide-react'
import type { Settings } from '@/lib/desktop'

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return <label className="setting-row"><span className="setting-label">{label}</span>
    <input className="switch" type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
  </label>
}

interface SettingsDialogProps {
  settings: Settings
  busy: boolean
  error: string
  demo: boolean
  onChange: (changes: Partial<Settings>) => void
  onReset: () => void
  onClose: () => void
}

export function SettingsDialog({ settings, busy, error, demo, onChange, onReset, onClose }: SettingsDialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => { ref.current?.showModal() }, [])
  const update = <K extends keyof Settings>(key: K, value: Settings[K]) => onChange({ [key]: value })
  return <dialog ref={ref} className="settings-dialog" onClose={onClose} onClick={(event) => { if (event.target === event.currentTarget) ref.current?.close() }}>
    <div className="dialog-header"><div><p className="eyebrow">PREFERENCES</p><h2>Settings</h2></div>
      <button className="icon-button" aria-label="Close settings" onClick={() => ref.current?.close()}><X size={17}/></button>
    </div>
    <fieldset className="settings-content" disabled={busy}>
      <p className="settings-group">GENERAL</p>
      {!demo && <Toggle label="Launch on Windows startup" checked={settings.startup} onChange={(value) => update('startup', value)} />}
      <Toggle label="Start minimized" checked={settings.startMinimized} onChange={(value) => update('startMinimized', value)} />
      <Toggle label="Minimize to system tray" checked={settings.minimizeToTray} onChange={(value) => update('minimizeToTray', value)} />
      <Toggle label="Close to system tray" checked={settings.closeToTray} onChange={(value) => update('closeToTray', value)} />
      <label className="setting-row"><span className="setting-label">Battery refresh interval</span>
        <select value={settings.refreshInterval} onChange={(event) => update('refreshInterval', Number(event.target.value))}>
          {![5, 10, 30, 60, 300].includes(settings.refreshInterval) && <option value={settings.refreshInterval}>{settings.refreshInterval} seconds</option>}
          <option value={5}>5 seconds</option><option value={10}>10 seconds</option><option value={30}>30 seconds</option><option value={60}>1 minute</option><option value={300}>5 minutes</option>
        </select>
      </label>
      <p className="settings-group">NOTIFICATIONS</p>
      <Toggle label="Low and critical battery notifications" checked={settings.lowNotifications} onChange={(value) => update('lowNotifications', value)} />
      <label className="setting-row"><span className="setting-label">Low battery threshold</span>
        <select value={settings.lowThreshold} onChange={(event) => update('lowThreshold', Number(event.target.value))}>
          {![10, 20, 25, 30, 40, 50].includes(settings.lowThreshold) && <option value={settings.lowThreshold}>{settings.lowThreshold}%</option>}
          {[10, 20, 25, 30, 40, 50].map((threshold) => <option key={threshold} value={threshold}>{threshold}%</option>)}
        </select>
      </label>
      <Toggle label="Charging complete notifications" checked={settings.chargedNotifications} onChange={(value) => update('chargedNotifications', value)} />
      <Toggle label="Controller disconnected notifications" checked={settings.disconnectNotifications} onChange={(value) => update('disconnectNotifications', value)} />
      <p className="settings-group">APPEARANCE</p>
      <label className="setting-row"><span className="setting-label">Theme</span>
        <select value={settings.theme} onChange={(event) => update('theme', event.target.value as Settings['theme'])}>
          <option value="dark">Dark</option><option value="light">Light</option><option value="system">System</option>
        </select>
      </label>
      <Toggle label="Show approximate percentage" checked={settings.showPercentage} onChange={(value) => update('showPercentage', value)} />
      <Toggle label="Enable animations" checked={settings.animations} onChange={(value) => update('animations', value)} />
      {error && <p className="settings-note application-error" role="alert">{error}</p>}
      <button className="copy-button" onClick={onReset}>Reset to defaults</button>
    </fieldset>
  </dialog>
}
