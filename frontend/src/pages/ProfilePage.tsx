import React, { useState } from 'react'
import { CheckCircle2, Save, ShieldCheck } from 'lucide-react'
import { api } from '../api'
import { useAuth } from '../context/AuthContext'
import type { Diet } from '../types'

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const ALLERGEN_OPTIONS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish']
const DIETS: { value: Diet; label: string; desc: string }[] = [
  { value: 'veg', label: 'Vegetarian', desc: 'Blocks egg & non-veg dishes' },
  { value: 'jain', label: 'Jain', desc: 'Only jain_friendly=true dishes' },
  { value: 'eggetarian', label: 'Eggetarian', desc: 'Allows veg & egg, blocks non-veg' },
  { value: 'nonveg', label: 'Non-Veg', desc: 'Allows all supported dish types' },
]

export const ProfilePage: React.FC = () => {
  const { user, refreshUser } = useAuth()
  const [name, setName] = useState(user?.name || '')
  const [city, setCity] = useState(user?.city || 'Bengaluru')
  const [address, setAddress] = useState(user?.address || '')
  const [diet, setDiet] = useState<Diet>(user?.diet || 'veg')
  const [allergens, setAllergens] = useState<string[]>(user?.allergens || [])
  const [budget, setBudget] = useState<string>(user?.default_budget ? String(user.default_budget) : '')
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]))
  }

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setSaved(false)
    setError(null)
    try {
      await api.updateMe({
        name,
        city,
        address,
        diet,
        allergens,
        default_budget: budget ? Number(budget) : undefined,
      })
      await refreshUser()
      setSaved(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update profile')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-6">
      <div className="mb-6">
        <h1 className="font-display text-3xl font-bold text-ink">Profile &amp; Safety Preferences</h1>
        <p className="mt-1 text-sm text-muted">
          These settings are enforced server-side on every cart addition, order preview, and MCP tool call.
        </p>
      </div>

      <form
        onSubmit={handleSave}
        className="space-y-6 rounded-3xl border border-ink/10 bg-white p-6 shadow-card sm:p-8"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-semibold text-ink/80">Name</label>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
            />
          </div>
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
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-semibold text-ink/80">Delivery Address</label>
            <input
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-ink/80">Default Budget (₹)</label>
            <input
              type="number"
              min={50}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              placeholder="500"
              className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label className="mb-2 block text-xs font-semibold text-ink/80">Dietary Rule</label>
          <div className="grid gap-2.5 sm:grid-cols-2">
            {DIETS.map((d) => (
              <button
                key={d.value}
                type="button"
                onClick={() => setDiet(d.value)}
                className={`rounded-2xl border p-3.5 text-left transition-colors ${
                  diet === d.value
                    ? 'border-leaf bg-leaf-soft'
                    : 'border-ink/10 bg-cream/40 hover:bg-sand'
                }`}
              >
                <div className={`text-sm font-bold ${diet === d.value ? 'text-leaf' : 'text-ink'}`}>
                  {d.label}
                </div>
                <div className="text-[11px] text-muted">{d.desc}</div>
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="mb-2 block text-xs font-semibold text-ink/80">Blocked Allergens</label>
          <div className="flex flex-wrap gap-2">
            {ALLERGEN_OPTIONS.map((a) => {
              const active = allergens.includes(a)
              return (
                <button
                  key={a}
                  type="button"
                  onClick={() => toggleAllergen(a)}
                  className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold capitalize transition-colors ${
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

        {error && <div className="rounded-xl bg-red-50 px-4 py-2.5 text-xs text-red-700">{error}</div>}
        {saved && (
          <div className="flex items-center gap-2 rounded-xl bg-leaf-soft px-4 py-2.5 text-xs font-semibold text-leaf">
            <CheckCircle2 className="h-4 w-4" /> Preferences saved and active for all MCP calls.
          </div>
        )}

        <div className="flex items-center justify-between pt-2">
          <div className="inline-flex items-center gap-1.5 text-[11px] text-muted">
            <ShieldCheck className="h-4 w-4 text-leaf" />
            Account ID: <code className="font-mono">{user?.id}</code>
          </div>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-full bg-accent px-5 py-2.5 text-sm font-semibold text-white shadow-lift hover:bg-accent-hover disabled:opacity-60"
          >
            <Save className="h-4 w-4" /> {saving ? 'Saving…' : 'Save Preferences'}
          </button>
        </div>
      </form>
    </div>
  )
}
