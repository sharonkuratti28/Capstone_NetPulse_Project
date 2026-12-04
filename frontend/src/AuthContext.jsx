import { useEffect, useState } from 'react'
import { AuthContext } from './authContext'
import { setAccessToken, setUnauthorizedHandler } from './apiClient'
import { requestLogin, requestProfile } from './authApi'

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null))
    return () => setUnauthorizedHandler(() => {})
  }, [])

  async function signIn(username, password) {
    setAccessToken(null)
    const tokenResponse = await requestLogin(username, password)
    setAccessToken(tokenResponse.access_token)
    try {
      const profile = await requestProfile()
      setUser(profile)
      return profile
    } catch (error) {
      setAccessToken(null)
      setUser(null)
      throw error
    }
  }

  function signOut() {
    setAccessToken(null)
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, signIn, signOut }}>
      {children}
    </AuthContext.Provider>
  )
}