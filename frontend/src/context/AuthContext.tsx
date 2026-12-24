import React, { createContext, useContext, useEffect, useState } from 'react'
import { api, getStoredToken, setStoredToken } from '../api'
import type { Diet, UserProfile } from '../types'

interface AuthContextValue {
  user: UserProfile | null
  token: string | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  signup: (payload: {
    name: string
    email: string
    password: string
    address: string
    city: string
    diet: Diet
    allergens: string[]
    default_budget?: number
  }) => Promise<void>
  quickEvalSession: (payload: { diet: Diet; allergens: string[]; city: string; budget: number }) => Promise<void>
  refreshUser: () => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [token, setToken] = useState<string | null>(getStoredToken())
  const [loading, setLoading] = useState<boolean>(true)

  const refreshUser = async () => {
    const existing = getStoredToken()
    if (!existing) {
      setUser(null)
      setToken(null)
      setLoading(false)
      return
    }
    try {
      const profile = await api.getMe()
      setUser(profile)
      setToken(existing)
    } catch {
      setStoredToken(null)
      setUser(null)
      setToken(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void refreshUser()
  }, [])

  const login = async (email: string, password: string) => {
    const res = await api.login({ email, password })
    setStoredToken(res.token)
    setToken(res.token)
    setUser(res.user)
  }

  const signup = async (payload: {
    name: string
    email: string
    password: string
    address: string
    city: string
    diet: Diet
    allergens: string[]
    default_budget?: number
  }) => {
    const res = await api.signup(payload)
    setStoredToken(res.token)
    setToken(res.token)
    setUser(res.user)
  }

  const quickEvalSession = async (payload: { diet: Diet; allergens: string[]; city: string; budget: number }) => {
    const res = await api.evalToken(payload)
    setStoredToken(res.token)
    setToken(res.token)
    const profile = await api.getMe()
    setUser(profile)
  }

  const logout = () => {
    setStoredToken(null)
    setToken(null)
    setUser(null)
  }

  return (
    <AuthContext.Provider
      value={{ user, token, loading, login, signup, quickEvalSession, refreshUser, logout }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
