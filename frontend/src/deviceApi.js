const devicesUrl = '/api/devices'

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

export async function fetchDevices(params = {}, options = {}) {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value) query.set(key, value)
  }
  const url = query.size ? `${devicesUrl}?${query.toString()}` : devicesUrl
  const response = await checkResponse(await fetch(url, options))
  return response.json()
}

export async function registerDevice(device) {
  const response = await checkResponse(await fetch(devicesUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(device),
  }))
  return response.json()
}