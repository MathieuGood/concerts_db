export interface User {
  id: number
  email: string
  name: string | null
  is_admin: boolean
  created_at: string
}

export function getToken(): string | null {
  return localStorage.getItem('access_token')
}

export function getStoredUser(): User | null {
  try {
    return JSON.parse(localStorage.getItem('user') ?? 'null') as User | null
  } catch {
    return null
  }
}

export function storeSession(token: string, user: User) {
  localStorage.setItem('access_token', token)
  localStorage.setItem('user', JSON.stringify(user))
}

export function removeSession() {
  localStorage.removeItem('access_token')
  localStorage.removeItem('user')
}
