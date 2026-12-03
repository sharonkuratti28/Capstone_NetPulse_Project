const devicesUrl = '/api/devices'
const deviceAnalyticsUrl = '/api/analytics/devices'

/** @typedef {{ value: string, count: number }} AnalyticsGroupCount */
/** @typedef {{ device_id: string, device_name: string, alert_count: number }} DeviceAlertCount */
/** @typedef {{ alert_id: number, device_id: string, device_name: string, message: string, timestamp: string }} LatestDeviceAlert */
/** @typedef {{ total_devices: number, online_devices: number, offline_devices: number, counts_by_device_type: AnalyticsGroupCount[], counts_by_status: AnalyticsGroupCount[], total_alerts: number, alert_counts_per_device: DeviceAlertCount[], repeated_alert_devices: DeviceAlertCount[], latest_alerts: LatestDeviceAlert[] }} DeviceAnalytics */

export class DeviceApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : `Request failed with status ${status}`)
    this.name = 'DeviceApiError'
    this.status = status
  }
}

async function checkResponse(response) {
  if (response.ok) return response

  let detail
  try {
    detail = (await response.json()).detail
  } catch {
    detail = undefined
  }
  throw new DeviceApiError(response.status, detail)
}

function isAnalyticsGroupCount(value) {
  return typeof value === 'object' && value !== null
    && typeof value.value === 'string'
    && Number.isInteger(value.count)
}

function isDeviceAlertCount(value) {
  return typeof value === 'object' && value !== null
    && typeof value.device_id === 'string'
    && typeof value.device_name === 'string'
    && Number.isInteger(value.alert_count)
}

function isLatestDeviceAlert(value) {
  return typeof value === 'object' && value !== null
    && Number.isInteger(value.alert_id)
    && typeof value.device_id === 'string'
    && typeof value.device_name === 'string'
    && typeof value.message === 'string'
    && typeof value.timestamp === 'string'
}

function isDeviceAnalytics(value) {
  if (typeof value !== 'object' || value === null) return false
  return Number.isInteger(value.total_devices)
    && Number.isInteger(value.online_devices)
    && Number.isInteger(value.offline_devices)
    && Array.isArray(value.counts_by_device_type)
    && value.counts_by_device_type.every(isAnalyticsGroupCount)
    && Array.isArray(value.counts_by_status)
    && value.counts_by_status.every(isAnalyticsGroupCount)
    && Number.isInteger(value.total_alerts)
    && Array.isArray(value.alert_counts_per_device)
    && value.alert_counts_per_device.every(isDeviceAlertCount)
    && Array.isArray(value.repeated_alert_devices)
    && value.repeated_alert_devices.every(isDeviceAlertCount)
    && Array.isArray(value.latest_alerts)
    && value.latest_alerts.every(isLatestDeviceAlert)
}

export async function fetchDevices(params = {}, options = {}) {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value) query.set(key, value)
  }
  const url = query.size ? `${devicesUrl}?${query.toString()}` : devicesUrl
  const response = await checkResponse(await fetch(url, options))
  return response.json()
}

/** @returns {Promise<DeviceAnalytics>} */
export async function fetchDeviceAnalytics(options = {}) {
  const response = await checkResponse(await fetch(deviceAnalyticsUrl, options))
  const data = await response.json()
  if (!isDeviceAnalytics(data)) throw new Error('Invalid device analytics response')
  return data
}

export async function registerDevice(device) {
  const response = await checkResponse(await fetch(devicesUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(device),
  }))
  return response.json()
}