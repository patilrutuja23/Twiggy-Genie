import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Clock,
  Filter,
  Search,
  Sparkles,
  Star,
  Store,
  X,
} from 'lucide-react'
import { api } from '../api'
import { DietDot } from '../components/Badges'
import { useAuth } from '../context/AuthContext'
import { useCart } from '../context/CartContext'
import type { Restaurant } from '../types'

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const CUISINES = [
  'All',
  'South Indian',
  'North Indian',
  'Chinese',
  'Biryani',
  'Street Food',
  'Healthy',
  'Desserts',
  'Seafood',
]

const NLP_EXAMPLES = [
  'spicy veg under 350 no peanut',
  'mild jain food under 300',
  'top rated biryani fast',
  'chinese without soy',
]

export const BrowsePage: React.FC = () => {
  const { user } = useAuth()
  const { addItem, busy: cartBusy, error: cartError, clearError } = useCart()

  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Smart NLP query
  const [nlpQuery, setNlpQuery] = useState('')
  const [extractedTags, setExtractedTags] = useState<string[]>([])
  const [nlpActive, setNlpActive] = useState(false)

  // Structured per-order filters (budget lives here — not in profile!)
  const [city, setCity] = useState(user?.city || 'Bengaluru')
  const [cuisine, setCuisine] = useState('All')
  const [openOnly, setOpenOnly] = useState(true)
  const [vegOnly, setVegOnly] = useState(false)
  const [jainOnly, setJainOnly] = useState(false)
  const [maxPrice, setMaxPrice] = useState<string>('')
  const [maxEta, setMaxEta] = useState<string>('')
  const [minRating, setMinRating] = useState<string>('')
  const [spiceMode, setSpiceMode] = useState<'any' | 'mild' | 'medium' | 'spicy'>('any')
  const [showFilters, setShowFilters] = useState(false)

  const loadStructured = async () => {
    setLoading(true)
    setError(null)
    setNlpActive(false)
    setExtractedTags([])
    try {
      const res = await api.searchRestaurants({
        city,
        cuisine: cuisine === 'All' ? undefined : cuisine,
        open_only: openOnly,
        veg_only: vegOnly ? true : undefined,
        jain_friendly: jainOnly ? true : undefined,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        max_eta_minutes: maxEta ? Number(maxEta) : undefined,
        min_rating: minRating ? Number(minRating) : undefined,
        max_spice_level: spiceMode === 'mild' ? 2 : spiceMode === 'medium' ? 3 : undefined,
        min_spice_level: spiceMode === 'medium' ? 2 : spiceMode === 'spicy' ? 3 : undefined,
        respect_user_diet: true,
        respect_user_allergens: true,
        limit: 30,
      })
      setRestaurants(res.restaurants)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load restaurants')
    } finally {
      setLoading(false)
    }
  }

  const runSmartSearch = async (queryText: string) => {
    const trimmed = queryText.trim()
    if (!trimmed) {
      void loadStructured()
      return
    }
    setLoading(true)
    setError(null)
    setNlpActive(true)
    try {
      const res = await api.smartSearchRestaurants(trimmed, { city, open_only: openOnly })
      setRestaurants(res.restaurants)
      setExtractedTags(res.extracted_tags)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Smart search failed')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!nlpActive) {
      void loadStructured()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [city, cuisine, openOnly, vegOnly, jainOnly, maxPrice, maxEta, minRating, spiceMode])

  const resetAll = () => {
    setNlpQuery('')
    setExtractedTags([])
    setNlpActive(false)
    setCuisine('All')
    setOpenOnly(true)
    setVegOnly(false)
    setJainOnly(false)
    setMaxPrice('')
    setMaxEta('')
    setMinRating('')
    setSpiceMode('any')
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 pb-24 sm:px-6">
      {/* Header + Smart NLP Preference Search */}
      <div className="mb-6 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <h1 className="font-display text-3xl font-bold text-ink">
            Explore restaurants in <span className="text-accent">{city}</span>
          </h1>
          <p className="mt-1 text-sm text-muted">
            Filtered for your <strong>{user?.diet}</strong> profile
            {user?.allergens?.length ? (
              <> · blocking <strong>{user.allergens.join(', ')}</strong></>
            ) : null}
            . Set today&apos;s budget or preferences anytime below.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={city}
            onChange={(e) => {
              setCity(e.target.value)
              setNlpActive(false)
            }}
            className="rounded-full border border-ink/15 bg-white px-4 py-2 text-xs font-semibold text-ink focus:border-accent focus:outline-none"
          >
            {CITIES.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => setShowFilters((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-full border px-4 py-2 text-xs font-semibold transition-colors ${
              showFilters ? 'border-ink bg-ink text-cream' : 'border-ink/15 bg-white text-ink hover:bg-sand'
            }`}
          >
            <Filter className="h-3.5 w-3.5" /> Filters
          </button>
        </div>
      </div>

      {/* NLP Preference Search Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          void runSmartSearch(nlpQuery)
        }}
        className="mb-3 flex items-center gap-2 rounded-2xl border border-ink/15 bg-white p-2 shadow-card"
      >
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent-soft text-accent">
          <Sparkles className="h-4 w-4" />
        </div>
        <input
          value={nlpQuery}
          onChange={(e) => setNlpQuery(e.target.value)}
          placeholder='Try: "spicy veg south indian under 350 in 35 mins no dairy"'
          className="flex-1 bg-transparent px-2 text-sm text-ink placeholder:text-muted focus:outline-none"
        />
        {nlpQuery && (
          <button
            type="button"
            onClick={() => {
              setNlpQuery('')
              void loadStructured()
            }}
            className="rounded-full p-1.5 text-muted hover:bg-sand hover:text-ink"
            aria-label="Clear search"
          >
            <X className="h-4 w-4" />
          </button>
        )}
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2 text-xs font-semibold text-white hover:bg-accent-hover transition-colors"
        >
          <Search className="h-3.5 w-3.5" /> Smart Search
        </button>
      </form>

      {/* NLP quick chips + extracted preference pills */}
      <div className="mb-5 flex flex-wrap items-center gap-2">
        {extractedTags.length > 0 ? (
          <>
            <span className="text-[11px] font-semibold text-muted">Understood:</span>
            {extractedTags.map((tag) => (
              <span
                key={tag}
                className="rounded-full border border-accent/25 bg-accent-soft px-2.5 py-0.5 text-[11px] font-semibold text-accent"
              >
                {tag}
              </span>
            ))}
            <button
              type="button"
              onClick={resetAll}
              className="text-[11px] font-semibold text-muted underline hover:text-ink"
            >
              Reset
            </button>
          </>
        ) : (
          <>
            <span className="text-[11px] font-medium text-muted">Try:</span>
            {NLP_EXAMPLES.map((ex) => (
              <button
                key={ex}
                type="button"
                onClick={() => {
                  setNlpQuery(ex)
                  void runSmartSearch(ex)
                }}
                className="rounded-full border border-ink/10 bg-white px-2.5 py-1 text-[11px] text-ink/75 hover:border-accent/40 hover:bg-accent-soft hover:text-accent transition-colors"
              >
                {ex}
              </button>
            ))}
          </>
        )}
      </div>

      {/* Expandable dynamic per-order filters */}
      {showFilters && (
        <div className="mb-5 grid gap-3 rounded-2xl border border-ink/10 bg-white p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-6">
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-muted">Today&apos;s Budget (max ₹/dish)</label>
            <input
              type="number"
              min={50}
              step={50}
              value={maxPrice}
              onChange={(e) => setMaxPrice(e.target.value)}
              placeholder="e.g. 300"
              className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3 py-1.5 text-xs focus:border-accent focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-muted">Max Delivery ETA (min)</label>
            <input
              type="number"
              min={15}
              step={5}
              value={maxEta}
              onChange={(e) => setMaxEta(e.target.value)}
              placeholder="e.g. 35"
              className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3 py-1.5 text-xs focus:border-accent focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-muted">Min Rating</label>
            <select
              value={minRating}
              onChange={(e) => setMinRating(e.target.value)}
              className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3 py-1.5 text-xs focus:border-accent focus:outline-none"
            >
              <option value="">Any</option>
              <option value="3.5">3.5+</option>
              <option value="4.0">4.0+</option>
              <option value="4.3">4.3+</option>
              <option value="4.5">4.5+</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-muted">Spice Preference</label>
            <select
              value={spiceMode}
              onChange={(e) => setSpiceMode(e.target.value as typeof spiceMode)}
              className="w-full rounded-xl border border-ink/15 bg-cream/40 px-3 py-1.5 text-xs focus:border-accent focus:outline-none"
            >
              <option value="any">Any spice</option>
              <option value="mild">Mild (0–2)</option>
              <option value="medium">Medium (2–3)</option>
              <option value="spicy">Spicy (3–5)</option>
            </select>
          </div>
          <div className="flex flex-wrap items-end gap-2 lg:col-span-2">
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-ink/15 px-3 py-1.5 text-xs font-medium">
              <input type="checkbox" checked={openOnly} onChange={(e) => setOpenOnly(e.target.checked)} className="accent-accent" />
              Open now
            </label>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-ink/15 px-3 py-1.5 text-xs font-medium">
              <input type="checkbox" checked={vegOnly} onChange={(e) => setVegOnly(e.target.checked)} className="accent-leaf" />
              Veg only
            </label>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-ink/15 px-3 py-1.5 text-xs font-medium">
              <input type="checkbox" checked={jainOnly} onChange={(e) => setJainOnly(e.target.checked)} className="accent-leaf" />
              Jain
            </label>
          </div>
        </div>
      )}

      {/* Cuisine Pills */}
      <div className="mb-6 flex gap-2 overflow-x-auto pb-1">
        {CUISINES.map((c) => (
          <button
            key={c}
            type="button"
            onClick={() => {
              setCuisine(c)
              setNlpActive(false)
            }}
            className={`shrink-0 rounded-full px-4 py-1.5 text-xs font-semibold transition-colors ${
              cuisine === c && !nlpActive
                ? 'bg-ink text-cream'
                : 'border border-ink/10 bg-white text-ink/75 hover:bg-sand'
            }`}
          >
            {c}
          </button>
        ))}
      </div>

      {cartError && (
        <div className="mb-4 flex items-center justify-between rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
          <span>{cartError}</span>
          <button onClick={clearError} className="font-bold underline">Dismiss</button>
        </div>
      )}
      {error && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div key={i} className="h-52 animate-pulse rounded-3xl bg-sand/70" />
          ))}
        </div>
      ) : restaurants.length === 0 ? (
        <div className="rounded-3xl border border-ink/10 bg-white p-12 text-center shadow-card">
          <Store className="mx-auto h-10 w-10 text-muted" />
          <h2 className="mt-3 font-display text-lg font-bold text-ink">No matching restaurants</h2>
          <p className="mt-1 text-sm text-muted">
            Try relaxing your budget, ETA, or spice filters—or switch city above.
          </p>
          <button
            onClick={resetAll}
            className="mt-4 rounded-full bg-ink px-5 py-2 text-xs font-semibold text-cream"
          >
            Reset Filters
          </button>
        </div>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {restaurants.map((r) => (
            <div
              key={r.id}
              className="group flex flex-col justify-between rounded-3xl border border-ink/10 bg-white p-5 shadow-card transition-all hover:-translate-y-0.5 hover:border-accent/30"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <Link to={`/restaurants/${r.id}`} className="min-w-0 flex-1">
                    <h2 className="truncate font-display text-lg font-bold text-ink group-hover:text-accent transition-colors">
                      {r.name}
                    </h2>
                    <div className="mt-0.5 text-xs text-muted">
                      {r.cuisine} · {r.open_hours}
                    </div>
                  </Link>
                  <div className="inline-flex shrink-0 items-center gap-1 rounded-full bg-leaf-soft px-2.5 py-1 text-xs font-bold text-leaf">
                    <Star className="h-3 w-3 fill-leaf" /> {r.rating}
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-3 text-xs">
                  {r.eta_minutes !== undefined && (
                    <span className="inline-flex items-center gap-1 font-semibold text-ink/80">
                      <Clock className="h-3.5 w-3.5 text-accent" /> ~{r.eta_minutes} mins
                    </span>
                  )}
                  {r.min_price !== undefined && (
                    <span className="text-muted">₹{r.min_price}–₹{r.max_price}</span>
                  )}
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                      r.is_open ? 'bg-leaf-soft text-leaf' : 'bg-red-50 text-red-700'
                    }`}
                  >
                    {r.is_open ? 'Open' : 'Closed'}
                  </span>
                </div>

                {r.sample_dishes && r.sample_dishes.length > 0 && (
                  <div className="mt-4 space-y-2 border-t border-ink/5 pt-3">
                    {r.sample_dishes.slice(0, 2).map((d) => (
                      <div key={d.id} className="flex items-center justify-between gap-2 text-xs">
                        <div className="flex min-w-0 items-center gap-1.5">
                          <DietDot vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                          <span className="truncate font-medium text-ink">{d.name}</span>
                        </div>
                        <button
                          type="button"
                          disabled={!r.is_open || d.safe_for_user === false || cartBusy}
                          onClick={() => void addItem(d.id, 1)}
                          className="shrink-0 rounded-full border border-accent/30 bg-accent-soft px-2.5 py-0.5 text-[11px] font-bold text-accent hover:bg-accent hover:text-white disabled:opacity-40 transition-colors"
                        >
                          + ₹{d.price}
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <Link
                to={`/restaurants/${r.id}`}
                className="mt-4 block rounded-full border border-ink/10 bg-cream py-2 text-center text-xs font-semibold text-ink hover:bg-ink hover:text-cream transition-colors"
              >
                View Full Menu →
              </Link>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
