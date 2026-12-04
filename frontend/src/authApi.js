import { apiRequest } from './apiClient'

export async function requestLogin(username, password) {
  const response = await apiRequest('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
    skipAuth: true,
  })
  return response.json()
}

export async function requestProfile() {
  const response = await apiRequest('/auth/me')
  return response.json()
}