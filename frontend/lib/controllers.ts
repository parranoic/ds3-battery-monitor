export type BatteryLevel = 'full' | 'high' | 'medium' | 'low' | 'critical' | 'unknown'
export type ConnectionType = 'USB' | 'Bluetooth' | 'Unknown'
export type ConnectionStatus = 'connected' | 'disconnected' | 'driver-error'

export interface Controller {
  id: string
  name: string
  player: number | null
  vendorId: string | null
  productId: string | null
  deviceInstancePath: string | null
  connectionType: ConnectionType
  connectionStatus: ConnectionStatus
  approximatePercentage: number | null
  batteryLevel: BatteryLevel
  charging: boolean
  fullyCharged: boolean
  rawBatteryStatus: number | null
  driver: string
  backend: string
  lastUpdated: string | null
  freshness: 'current' | 'stale' | 'unavailable'
  diagnostic: string | null
}

export function batteryLabel(controller?: Controller): string {
  if (!controller) return 'Unavailable'
  if (controller.connectionStatus === 'driver-error') return 'Unsupported'
  if (controller.connectionStatus === 'disconnected') return 'Disconnected'
  if (controller.charging) return 'Charging'
  if (controller.fullyCharged) return 'Fully charged'
  const { batteryLevel } = controller
  return batteryLevel.charAt(0).toUpperCase() + batteryLevel.slice(1)
}

export function batterySegments(controller?: Controller): number {
  if (!controller || controller.connectionStatus !== 'connected') return 0
  if (controller.charging) return 5
  return ({ full: 5, high: 4, medium: 3, low: 2, critical: 1, unknown: 0 })[controller.batteryLevel]
}
