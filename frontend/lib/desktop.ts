import type { Controller } from './controllers'

export interface Settings {
  startup: boolean
  startMinimized: boolean
  minimizeToTray: boolean
  closeToTray: boolean
  refreshInterval: number
  lowNotifications: boolean
  lowThreshold: number
  chargedNotifications: boolean
  disconnectNotifications: boolean
  theme: 'dark' | 'light' | 'system'
  showPercentage: boolean
  animations: boolean
}

export const defaultSettings: Settings = {
  startup: false, startMinimized: false, minimizeToTray: true, closeToTray: true,
  refreshInterval: 5, lowNotifications: true, lowThreshold: 25, chargedNotifications: true,
  disconnectNotifications: false, theme: 'dark', showPercentage: true, animations: true,
}

export type NativeAction = 'minimize' | 'maximize' | 'close' | 'refresh' | 'exit' | 'open_driver_guide'

export interface Snapshot {
  controllers: Controller[]
  settings: Settings
  version: string
  demo: boolean
  scanning: boolean
  error: string | null
  checkedAt: string | null
  backend: string
  settingsRequest: number
}

interface DesktopApi {
  get_snapshot(): Promise<Snapshot>
  update_settings(changes: Partial<Settings>): Promise<Settings>
  reset_settings(): Promise<Settings>
  action(action: NativeAction): Promise<boolean>
  copy_diagnostics(): Promise<boolean>
}

declare global {
  interface Window {
    pywebview?: { api: DesktopApi }
  }
}

export function desktopApi() {
  return typeof window === 'undefined' ? undefined : window.pywebview?.api
}
