import { api, clearCache } from './api'
import { getStoredUser, getToken, removeSession, storeSession, type User } from './session'

export { getStoredUser, type User }

export interface LoginResponse {
  access_token: string
  token_type: string
  user: User
}

export function login(email: string, password: string): Promise<LoginResponse> {
  return api.post<LoginResponse>('/auth/login', { email, password })
}

export function saveSession(data: LoginResponse) {
  storeSession(data.access_token, data.user)
  clearCache()
}

export function clearSession() {
  removeSession()
  clearCache()
}

export function isLoggedIn(): boolean {
  return !!getToken() && !!getStoredUser()
}

export function getMe(): Promise<User> {
  return api.get<User>('/auth/me')
}

export async function changePassword(current_password: string, new_password: string): Promise<void> {
  await api.put('/auth/change-password', { current_password, new_password })
}
