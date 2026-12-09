'use client'

import { useEffect, useRef, useState } from 'react'
import { Activity, Battery, Bluetooth, Check, ChevronDown, CircleHelp, Clipboard, ExternalLink, Gamepad2, Minus, RefreshCw, Settings2, Square, Usb, X, Zap } from 'lucide-react'
import { batteryLabel, batterySegments, type Controller } from '@/lib/controllers'
import { defaultSettings, desktopApi, type NativeAction, type Settings, type Snapshot } from '@/lib/desktop'
import { SettingsDialog } from '@/components/settings-dialog'

function SegmentBattery({ controller, small = false, hidePercentage = false }: { controller?: Controller; small?: boolean; hidePercentage?: boolean }) {
  const count = batterySegments(controller)
  const tone = controller?.charging ? 'charging' : controller?.batteryLevel ?? 'unknown'
  const percentage = controller?.approximatePercentage
  const label = batteryLabel(controller) + ' battery' + (!hidePercentage && percentage != null ? ', approximately ' + percentage + ' percent' : '')
  return <div className={['battery-segments', small ? 'small' : '', tone].join(' ')} role="img" aria-label={label}>
    {Array.from({ length: 5 }, (_, index) => <span key={index} className={index < count ? 'filled' : ''} />)}
  </div>
}

function readingTime(timestamp: string | null | undefined) {
  return timestamp ? new Date(timestamp).toLocaleString() : 'Unavailable'
}

function Diagnostics({ controller, snapshot }: { controller?: Controller; snapshot: Snapshot | null }) {
  const [copyStatus, setCopyStatus] = useState('')
  const entries = [
    ['Detected devices', String(snapshot?.controllers.filter((item) => item.connectionStatus !== 'disconnected').length ?? 0)],
    ['Device name', controller?.name],
    ['Device instance path', controller?.deviceInstancePath],
    ['Vendor ID', controller?.vendorId],
    ['Product ID', controller?.productId],
    ['Connection interface', controller?.connectionType],
    ['Controller/player', controller?.player],
    ['Installed driver', controller?.driver],
    ['Selected backend', controller?.backend ?? snapshot?.backend],
    ['Raw battery status', controller?.rawBatteryStatus == null ? null : '0x' + controller.rawBatteryStatus.toString(16).padStart(2, '0').toUpperCase()],
    ['Normalized status', controller ? batteryLabel(controller) : null],
    ['Data freshness', controller?.freshness],
    ['Last successful reading', snapshot?.demo ? 'Demo reading' : readingTime(controller?.lastUpdated)],
    ['Last scan', snapshot?.demo ? 'Demo reading' : readingTime(snapshot?.checkedAt)],
    ['Diagnostics', controller?.diagnostic ?? snapshot?.error ?? 'No error reported'],
    ['Application version', snapshot?.version],
  ]
  async function copy() {
    try {
      setCopyStatus(await desktopApi()?.copy_diagnostics() ? 'Copied' : 'Clipboard unavailable')
    } catch {
      setCopyStatus('Clipboard unavailable')
    }
  }
  return <details className="diagnostics">
    <summary><span><Activity size={15}/> Technical information</span><ChevronDown size={15}/></summary>
    <div className="diagnostic-content">
      <div className="diagnostic-grid">{entries.map(([key, value]) => <div key={key}><span>{key}</span><strong>{value ?? 'Unavailable'}</strong></div>)}</div>
      {(snapshot?.controllers.length ?? 0) > 1 && <ul className="diagnostic-devices" aria-label="All detected devices">
        {snapshot?.controllers.map((item) => <li key={item.id}>{item.name} · {item.connectionType} · {batteryLabel(item)}</li>)}
      </ul>}
      <button className="copy-button" onClick={copy} disabled={!snapshot}>
        {copyStatus === 'Copied' ? <Check size={14}/> : <Clipboard size={14}/>} {copyStatus || 'Copy diagnostics'}
      </button>
    </div>
  </details>
}

function TrayPanel({ controller, showPercentage, onSettings, onClose, act }: {
  controller?: Controller
  showPercentage: boolean
  onSettings: () => void
  onClose: () => void
  act: (action: NativeAction) => void
}) {
  const run = (action: NativeAction) => { act(action); onClose() }
  return <div className="tray-menu" aria-label="Tray controls">
    <div className="tray-title"><Gamepad2 size={17}/><div>
      <strong>{controller?.name ?? 'No controller'}</strong>
      <span>{controller?.connectionStatus === 'connected'
        ? controller.connectionType + ' · ' + batteryLabel(controller) + (showPercentage && controller.approximatePercentage !== null ? ' · ≈' + controller.approximatePercentage + '%' : '')
        : 'No battery reading'}</span>
    </div></div>
    <div className="tray-divider"/>
    <button onClick={onClose}>Open application</button>
    <button onClick={() => run('refresh')}>Refresh</button>
    <button onClick={() => { onClose(); onSettings() }}>Settings</button>
    <div className="tray-divider"/><button onClick={() => run('exit')}>Exit</button>
  </div>
}

export function Monitor() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [trayOpen, setTrayOpen] = useState(false)
  const [settingsBusy, setSettingsBusy] = useState(false)
  const [settingsError, setSettingsError] = useState('')
  const [bridgeError, setBridgeError] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const saving = useRef(false)
  const revision = useRef(0)
  const settingsRequest = useRef(0)

  useEffect(() => {
    let disposed = false
    let pending = false
    async function read() {
      const api = desktopApi()
      if (!api || pending) return
      pending = true
      const requestedRevision = revision.current
      try {
        const next = await api.get_snapshot()
        if (disposed) return
        setSnapshot((previous) => ({
          ...next,
          settings: previous && (saving.current || revision.current !== requestedRevision) ? previous.settings : next.settings,
        }))
        setBridgeError('')
        if (next.settingsRequest > settingsRequest.current) {
          settingsRequest.current = next.settingsRequest
          setSettingsOpen(true)
        }
      } catch {
        if (!disposed) setBridgeError('Desktop connection temporarily unavailable.')
      } finally {
        pending = false
      }
    }
    void read()
    window.addEventListener('pywebviewready', read)
    const timer = window.setInterval(read, 1000)
    return () => {
      disposed = true
      window.removeEventListener('pywebviewready', read)
      window.clearInterval(timer)
    }
  }, [])

  async function save(changes?: Partial<Settings>) {
    const api = desktopApi()
    if (!api || saving.current) return
    saving.current = true
    revision.current += 1
    setSettingsBusy(true)
    setSettingsError('')
    try {
      const next = await (changes ? api.update_settings(changes) : api.reset_settings())
      setSnapshot((previous) => previous ? { ...previous, settings: next } : previous)
    } catch (error) {
      setSettingsError(error instanceof Error ? error.message : 'Settings could not be saved.')
    } finally {
      revision.current += 1
      saving.current = false
      setSettingsBusy(false)
    }
  }

  async function act(action: NativeAction) {
    const api = desktopApi()
    if (!api) return
    if (action === 'refresh') setRefreshing(true)
    try {
      await api.action(action)
    } catch {
      setBridgeError('The desktop action could not be completed.')
    } finally {
      if (action === 'refresh') window.setTimeout(() => setRefreshing(false), 1200)
    }
  }

  const settings = snapshot?.settings ?? defaultSettings
  const controllers = snapshot?.controllers ?? []
  const controller = controllers.find((item) => item.id === selectedId)
    ?? controllers.find((item) => item.connectionStatus !== 'disconnected') ?? controllers[0]
  const connected = controller?.connectionStatus === 'connected'
  const driverIssue = controller?.connectionStatus === 'driver-error'
  const disconnected = controller?.connectionStatus === 'disconnected'
  const searching = !bridgeError && (!snapshot || (!snapshot.checkedAt && snapshot.scanning))
  const status = searching ? 'Searching' : bridgeError || snapshot?.error ? 'Communication issue'
    : driverIssue ? 'Driver issue' : disconnected ? 'Disconnected' : connected ? 'Connected' : 'Not connected'
  const percentage = settings.showPercentage && connected ? controller?.approximatePercentage : null
  const tone = controller?.charging ? 'charging' : controller?.batteryLevel ?? 'unknown'
  const battery = connected ? batteryLabel(controller) : driverIssue ? 'Unsupported' : disconnected ? 'Disconnected' : searching ? 'Searching' : 'Not connected'
  const statusText = controller?.diagnostic || snapshot?.error || bridgeError
    || 'Connect a controller via USB or Bluetooth to get started.'
  const showDriverLink = driverIssue
  const className = ['desktop', 'theme-' + settings.theme, settings.animations ? '' : 'no-animations'].join(' ')

  return <main className={className}>
    <div className="desktop-wrap">
      <section className="window" aria-label="DS3 Battery Monitor application">
        <header className="titlebar">
          <div className="app-identity pywebview-drag-region"><span className="app-icon pywebview-drag-region"><Gamepad2 size={16}/></span><span className="pywebview-drag-region">DS3 Battery Monitor</span></div>
          <div className="window-controls">
            <button aria-label="Minimize window" onClick={() => void act('minimize')}><Minus size={15}/></button>
            <button aria-label="Maximize or restore window" onClick={() => void act('maximize')}><Square size={11}/></button>
            <button className="close-window" aria-label="Close window" onClick={() => void act('close')}><X size={15}/></button>
          </div>
        </header>
        <div className="app-content">
          <div className="topline">
            <div><div className="section-kicker" aria-live="polite"><span className={'status-dot ' + (connected ? 'online' : '')}/>{status}{snapshot?.demo && ' · Demo mode'}</div><h1>Controller overview</h1></div>
            <button className="settings-button" onClick={() => setSettingsOpen(true)} aria-label="Open settings" disabled={!snapshot}><Settings2 size={16}/><span>Settings</span></button>
          </div>
          <div className="overview">
            <div className="controller-side">
              <div className="controller-heading"><div className="device-icon"><Gamepad2 size={17}/></div><div><h2>{controller?.name ?? 'DualShock 3'}</h2>
                {controller?.player != null && <p>Player {controller.player}</p>}</div></div>
              <div className={'artwork ' + (connected ? '' : 'muted-art')}><img src="./dualshock-3.png" alt="Black DualShock 3 controller" /></div>
              <div className="device-meta">
                {controller && controller.connectionType !== 'Unknown' && <span>{controller.connectionType === 'Bluetooth' ? <Bluetooth size={14}/> : <Usb size={14}/>} {controller.connectionType}</span>}
                {controller && controller.connectionType !== 'Unknown' && <span className="meta-divider"/>}
                <span>{connected ? <span className="tiny-dot"/> : <CircleHelp size={14}/>} {controller ? status : searching ? 'Looking for devices' : 'Waiting for a controller'}</span>
              </div>
            </div>
            <div className="battery-side">
              <div className="battery-top"><span className="eyebrow">BATTERY LEVEL</span><span className="battery-icon"><Battery size={17}/></span></div>
              <div className="battery-number">{percentage != null
                ? <><span className="approx" aria-label="Approximately">≈</span>{percentage}<span className="percent">%</span></>
                : <span className="battery-word">{battery}</span>}</div>
              <SegmentBattery controller={controller} hidePercentage={!settings.showPercentage}/>
              {connected && <>
                <div className={'battery-status ' + tone}>{controller?.charging && <Zap size={14} fill="currentColor"/>}<span className="status-indicator"/>{batteryLabel(controller)}</div>
                <p className="last-reading">Last reading <span>{snapshot?.demo ? 'Demo reading' : readingTime(controller?.lastUpdated)}</span></p>
              </>}
              {(!connected || controller?.diagnostic || bridgeError || snapshot?.error) &&
                <p className="empty-copy">{statusText || 'Waiting for a controller.'}</p>}
              {showDriverLink && <button className="copy-button" onClick={() => void act('open_driver_guide')}><ExternalLink size={14}/> Driver setup</button>}
            </div>
          </div>
          {controllers.length > 1 && <div className="controller-list" aria-label="Controllers">{controllers.map((item) =>
            <button key={item.id} className={'controller-card ' + (item.id === controller?.id ? 'selected' : '')}
              onClick={() => setSelectedId(item.id)} aria-pressed={item.id === controller?.id} title={item.deviceInstancePath ?? undefined}>
              <Gamepad2 size={19}/><span><strong>{item.player != null ? 'Player ' + item.player : item.name}</strong>
                <small>{item.connectionType} · {batteryLabel(item)}</small></span><SegmentBattery controller={item} small hidePercentage={!settings.showPercentage}/>
            </button>
          )}</div>}
          <Diagnostics controller={controller} snapshot={snapshot}/>
        </div>
        <footer className="footer">
          <div>{snapshot?.version && <span>v{snapshot.version}</span>}<span className="footer-dot">·</span><span>Open source</span></div>
          <div className="footer-actions">
            <button onClick={() => setTrayOpen(!trayOpen)} aria-expanded={trayOpen}><span className={'tray-battery ' + tone}><Battery size={15}/></span><span>Tray</span></button>
            <span className="footer-separator"/><button onClick={() => void act('refresh')} disabled={!snapshot}><RefreshCw size={14}/><span>{refreshing ? 'Checking…' : 'Refresh'}</span></button>
          </div>
          {trayOpen && <TrayPanel controller={controller} showPercentage={settings.showPercentage}
            onSettings={() => setSettingsOpen(true)} onClose={() => setTrayOpen(false)} act={(action) => void act(action)}/>}
        </footer>
      </section>
    </div>
    {settingsOpen && <SettingsDialog settings={settings} busy={settingsBusy} error={settingsError} demo={snapshot?.demo ?? false}
      onChange={(changes) => void save(changes)} onReset={() => void save()} onClose={() => setSettingsOpen(false)}/>}
  </main>
}
