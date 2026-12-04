const apiPrefix = '/api'

let accessToken = null
let onUnauthorized = () => {}

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : `Request failed with status ${status}`)
    this.name = 'ApiError'
    this.status = status
  }
}

export function setAccessToken(token) {
  accessToken = token
}

export function setUnauthorizedHandler(handler) {
  onUnauthorized = handler
}

export async function apiRequest(path, options = {}) {
  const { skipAuth = false, headers: suppliedHeaders, ...requestOptions } = options
  const headers = new Headers(suppliedHeaders)
  if (!skipAuth && accessToken) headers.set('Authorization', `Bearer ${accessToken}`)

  const response = await fetch(`${apiPrefix}${path}`, { ...requestOptions, headers })
  if (response.status === 401 && !skipAuth && accessToken) {
    accessToken = null
    onUnauthorized()
  }
  if (response.ok) return response

  let detail
  try {
    detail = (await response.json()).detail
  } catch {
    detail = undefined
  }
  throw new ApiError(response.status, detail)
}