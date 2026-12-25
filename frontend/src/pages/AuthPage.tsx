import React, { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { AlertCircle, ShieldCheck, Sparkles, Zap } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import type { Diet } from '../types'

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const ALLERGEN_OPTIONS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish']
const DIETS: { value: Diet; label: string }[] = [
  { value: 'veg', label: 'Vegetarian' },
  { value: 'jain', label: 'Jain' },
  { value: 'eggetarian', label: 'Eggetarian' },
  { value: 'nonveg', label: 'Non-Veg' },
]

export const AuthPage: React.FC = () => {
  const [params] = useSearchParams()
  const initialTab = params.get('mode') === 'signup' ? 'signup' : 'login'
  const [tab, setTab] = useState<'login' | 'signup' | 'eval'>(initialTab)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  const { login, signup, quickEvalSession } = useAuth()

  // Login
  const [loginEmail, setLoginEmail] = useState('')
  const [loginPassword, setLoginPassword] = useState('')

  // Signup & Eval shared preferences
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [address, setAddress] = useState('')
  const [city, setCity] = useState('Bengaluru')
  const [diet, setDiet] = useState<Diet>('veg')
  const [allergens, setAllergens] = useState<string[]>([])
  const [budget, setBudget] = useState<number>(500)

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]))
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      if (tab === 'login') {
        await login(loginEmail, loginPassword)
      } else if (tab === 'signup') {
        await signup({
          name,
          email,
          password,
          address: address || `City Center, ${city}`,
          city,
          diet,
          allergens,
        })
      } else {
        await quickEvalSession({ diet, allergens, city, budget: budget > 0 ? budget : 500 })
      }
      navigate('/browse')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-xl flex-col justify-center px-4 py-12">
      <div className="rounded-3xl border border-ink/10 bg-white p-6 shadow-card sm:p-8">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-accent text-white shadow-lift">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h1 className="font-display text-2xl font-bold text-ink">Welcome to Twiggy Genie</h1>
            <p className="text-xs text-muted">Authenticated sessions isolate every cart, order, and MCP call.</p>
          </div>
        </div>

        {/* Mode tabs */}
        <div className="mb-6 grid grid-cols-3 gap-1 rounded-2xl bg-sand p-1 text-xs font-semibold">
          {(['login', 'signup', 'eval'] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => {
                setTab(t)
                setError(null)
              }}
              className={`rounded-xl py-2 capitalize transition-colors ${
                tab === t ? 'bg-white text-ink shadow-sm' : 'text-muted hover:text-ink'
              }`}
            >
              {t === 'eval' ? 'Quick Demo' : t === 'signup' ? 'Create Account' : 'Sign In'}
            </button>
          ))}
        </div>

        {error && (
          <div className="mb-4 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {tab === 'login' && (
            <>
              <div>
                <label className="mb-1 block text-xs font-semibold text-ink/80">Email</label>
                <input
                  type="email"
                  required
                  value={loginEmail}
                  onChange={(e) => setLoginEmail(e.target.value)}
                  className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
                  placeholder="you@example.com"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-ink/80">Password</label>
                <input
                  type="password"
                  required
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                  className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
                  placeholder="••••••••"
                />
              </div>
            </>
          )}

          {tab === 'signup' && (
            <>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-ink/80">Full Name</label>
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
                    placeholder="Asha Rao"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-ink/80">Email</label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
                    placeholder="asha@example.com"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-ink/80">Password</label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
                  placeholder="Min 6 characters"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-ink/80">Delivery Address</label>
                <input
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
                  placeholder="12 Indiranagar 100ft Rd"
                />
              </div>
            </>
          )}

          {tab === 'eval' && (
            <div className="rounded-xl border border-leaf/20 bg-leaf-soft px-3.5 py-2.5 text-xs text-leaf flex items-start gap-2">
              <Zap className="h-4 w-4 shrink-0 mt-0.5" />
              <span>
                Calls <code className="font-semibold">POST /api/eval/token</code> to provision a fresh isolated user and JWT usable across both Genie chat and <code className="font-semibold">/mcp</code>.
              </span>
            </div>
          )}

          {(tab === 'signup' || tab === 'eval') && (
            <>
              <div className={tab === 'eval' ? 'grid gap-3 sm:grid-cols-2' : ''}>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-ink/80">City</label>
                  <select
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
                  >
                    {CITIES.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                </div>
                {tab === 'eval' && (
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-ink/80">Demo Budget (₹)</label>
                    <input
                      type="number"
                      min={100}
                      step={50}
                      value={budget}
                      onChange={(e) => setBudget(Number(e.target.value))}
                      className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
                    />
                  </div>
                )}
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-ink/80">Diet Preference</label>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  {DIETS.map((d) => (
                    <button
                      key={d.value}
                      type="button"
                      onClick={() => setDiet(d.value)}
                      className={`rounded-xl border px-3 py-2 text-xs font-semibold transition-colors ${
                        diet === d.value
                          ? 'border-leaf bg-leaf-soft text-leaf'
                          : 'border-ink/10 bg-white text-ink/70 hover:bg-sand'
                      }`}
                    >
                      {d.label}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-ink/80">
                  Allergens to Block (Backend-Enforced)
                </label>
                <div className="flex flex-wrap gap-1.5">
                  {ALLERGEN_OPTIONS.map((a) => {
                    const active = allergens.includes(a)
                    return (
                      <button
                        key={a}
                        type="button"
                        onClick={() => toggleAllergen(a)}
                        className={`rounded-full border px-3 py-1 text-xs font-medium capitalize transition-colors ${
                          active
                            ? 'border-red-300 bg-red-50 text-red-700'
                            : 'border-ink/10 bg-white text-muted hover:text-ink'
                        }`}
                      >
                        {a.replace('_', ' ')}
                      </button>
                    )
                  })}
                </div>
              </div>
            </>
          )}

          <button
            type="submit"
            disabled={busy}
            className="mt-2 flex w-full items-center justify-center gap-2 rounded-full bg-accent py-3 text-sm font-semibold text-white shadow-lift hover:bg-accent-hover disabled:opacity-60 transition-colors"
          >
            {busy ? 'Authenticating…' : tab === 'login' ? 'Sign In' : tab === 'signup' ? 'Create Account & Start' : 'Start Fresh Demo Session'}
          </button>
        </form>

        <div className="mt-5 flex items-center justify-center gap-1.5 text-[11px] text-muted">
          <ShieldCheck className="h-3.5 w-3.5 text-leaf" />
          Passwords hashed with bcrypt · Scoped HS256 JWT tokens
        </div>
      </div>
    </div>
  )
}
