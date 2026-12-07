import { useCallback, useEffect, useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { api, tokenStore } from "./api"
import { AuthContext } from "./authContext"


export function AuthProvider({ children }) {
  const queryClient = useQueryClient()
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(Boolean(tokenStore.get()))

  const loadMe = useCallback(async () => {
    if (!tokenStore.get()) { setUser(null); setLoading(false); return }
    try {
      setUser(await api.get("/auth/me"))
    } catch {
      tokenStore.set(null)
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadMe() }, [loadMe])

  const logout = useCallback(() => {
    tokenStore.set(null)
    setUser(null)
    queryClient.clear()
  }, [queryClient])

  useEffect(() => {
    const onLogout = () => logout()
    window.addEventListener("auth:logout", onLogout)
    return () => window.removeEventListener("auth:logout", onLogout)
  }, [logout])

  const acceptToken = async (data) => {
    tokenStore.set(data.access_token)
    setLoading(true)
    await loadMe()
  }

  const login = async (email, password) =>
    acceptToken(await api.post("/auth/login", undefined, { form: { username: email, password } }))
  const register = async (email, password, displayName = "") =>
    acceptToken(await api.post("/auth/register", { email, password, display_name: displayName }))

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, refreshUser: loadMe, setUser }}>
      {children}
    </AuthContext.Provider>
  )
}
