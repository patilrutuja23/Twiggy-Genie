import React, { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Clock,
  Minus,
  Plus,
  Search,
  ShoppingBag,
  Star,
} from 'lucide-react'
import { api } from '../api'
import { DietDot, SafetyPill, SpiceBadge } from '../components/Badges'
import { useCart } from '../context/CartContext'
import type { Dish, Restaurant } from '../types'

export const RestaurantMenuPage: React.FC = () => {
  const { id } = useParams<{ id: string }>()
  const { cart, busy, error: cartError, clearError, addItem, updateQty, setDrawerOpen } = useCart()

  const [restaurant, setRestaurant] = useState<Restaurant | null>(null)
  const [dishes, setDishes] = useState<Dish[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [search, setSearch] = useState('')
  const [safeOnly, setSafeOnly] = useState(false)
  const [vegOnly, setVegOnly] = useState(false)
  const [jainOnly, setJainOnly] = useState(false)
  const [spiceFilter, setSpiceFilter] = useState<'all' | 'mild' | 'spicy'>('all')

  useEffect(() => {
    if (!id) return
    setLoading(true)
    api
      .getMenu(id)
      .then((res) => {
        setRestaurant(res.restaurant)
        setDishes(res.dishes)
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load menu'))
      .finally(() => setLoading(false))
  }, [id])

  const getQtyInCart = (dishId: string) =>
    cart?.items.find((ci) => ci.dish_id === dishId)?.quantity || 0

  const filtered = dishes.filter((d) => {
    if (search.trim() && !d.name.toLowerCase().includes(search.trim().toLowerCase())) return false
    if (safeOnly && d.safe_for_user === false) return false
    if (vegOnly && d.veg_type !== 'veg') return false
    if (jainOnly && !d.jain_friendly) return false
    if (spiceFilter === 'mild' && d.spice_level > 2) return false
    if (spiceFilter === 'spicy' && d.spice_level < 3) return false
    return true
  })

  if (loading) {
    return <div className="py-20 text-center text-sm text-muted">Loading menu…</div>
  }
  if (error || !restaurant) {
    return (
      <div className="mx-auto max-w-xl px-4 py-20 text-center">
        <p className="text-sm text-red-700">{error || 'Restaurant not found'}</p>
        <Link to="/browse" className="mt-4 inline-block text-sm font-semibold text-accent hover:underline">
          ← Back to Browse
        </Link>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 pb-28 sm:px-6">
      <Link to="/browse" className="mb-4 inline-flex items-center gap-1.5 text-xs font-semibold text-muted hover:text-ink">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to restaurants
      </Link>

      {/* Restaurant Header */}
      <div className="mb-6 rounded-3xl border border-ink/10 bg-white p-6 shadow-card">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="font-display text-3xl font-bold text-ink">{restaurant.name}</h1>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase ${
                  restaurant.is_open ? 'bg-leaf-soft text-leaf' : 'bg-red-50 text-red-700'
                }`}
              >
                {restaurant.is_open ? 'Open' : 'Closed'}
              </span>
            </div>
            <p className="mt-1 text-sm text-muted">
              {restaurant.cuisine} · {restaurant.city} · {restaurant.open_hours} · {restaurant.id}
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-ink/80">
              {restaurant.travel_minutes !== undefined && (
                <span className="inline-flex items-center gap-1 font-medium">
                  <Clock className="h-3.5 w-3.5 text-accent" /> ~{restaurant.distance_km} km away
                </span>
              )}
              <span>{dishes.length} menu items</span>
            </div>
          </div>
          <div className="inline-flex items-center gap-1.5 rounded-2xl bg-leaf-soft px-3.5 py-2 font-display text-base font-bold text-leaf">
            <Star className="h-4 w-4 fill-leaf" /> {restaurant.rating}
          </div>
        </div>
        {!restaurant.is_open && (
          <div className="mt-4 rounded-xl bg-red-50 px-4 py-2.5 text-xs font-medium text-red-700">
            This restaurant is currently closed. Ordering is blocked until it reopens.
          </div>
        )}
      </div>

      {/* Menu Filter Bar */}
      <div className="mb-5 flex flex-wrap items-center gap-2">
        <div className="flex min-w-[200px] flex-1 items-center gap-2 rounded-full border border-ink/15 bg-white px-4 py-2">
          <Search className="h-4 w-4 text-muted" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search dishes…"
            className="w-full bg-transparent text-xs text-ink focus:outline-none"
          />
        </div>
        <button
          onClick={() => setSafeOnly((v) => !v)}
          className={`rounded-full px-3.5 py-2 text-xs font-semibold border transition-colors ${
            safeOnly ? 'border-leaf bg-leaf-soft text-leaf' : 'border-ink/15 bg-white text-ink/75'
          }`}
        >
          Safe for me
        </button>
        <button
          onClick={() => setVegOnly((v) => !v)}
          className={`rounded-full px-3.5 py-2 text-xs font-semibold border transition-colors ${
            vegOnly ? 'border-leaf bg-leaf-soft text-leaf' : 'border-ink/15 bg-white text-ink/75'
          }`}
        >
          Veg
        </button>
        <button
          onClick={() => setJainOnly((v) => !v)}
          className={`rounded-full px-3.5 py-2 text-xs font-semibold border transition-colors ${
            jainOnly ? 'border-leaf bg-leaf-soft text-leaf' : 'border-ink/15 bg-white text-ink/75'
          }`}
        >
          Jain
        </button>
        <select
          value={spiceFilter}
          onChange={(e) => setSpiceFilter(e.target.value as typeof spiceFilter)}
          className="rounded-full border border-ink/15 bg-white px-3.5 py-2 text-xs font-semibold text-ink/80 focus:outline-none"
        >
          <option value="all">All spice</option>
          <option value="mild">Mild (0–2)</option>
          <option value="spicy">Spicy (3–5)</option>
        </select>
      </div>

      {cartError && (
        <div className="mb-4 flex items-center justify-between rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
          <span>{cartError}</span>
          <button onClick={clearError} className="font-bold underline">Dismiss</button>
        </div>
      )}

      {/* Dish List */}
      <div className="grid gap-3.5 sm:grid-cols-2">
        {filtered.map((d) => {
          const qty = getQtyInCart(d.id)
          const disabled = !restaurant.is_open || d.safe_for_user === false || busy
          return (
            <div
              key={d.id}
              className="flex items-start justify-between gap-4 rounded-2xl border border-ink/10 bg-white p-4 shadow-sm"
            >
              <div className="min-w-0 flex-1 space-y-2">
                <div className="flex items-center gap-2">
                  <DietDot vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                  <h3 className="truncate text-sm font-bold text-ink">{d.name}</h3>
                </div>
                <div className="font-display text-base font-bold text-ink">₹{d.price}</div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <SpiceBadge level={d.spice_level} />
                  <SafetyPill safe={d.safe_for_user} note={d.safety_note} />
                  {d.eta_minutes !== undefined && d.eta_minutes !== null && (
                    <span className="text-[11px] text-muted">~{d.eta_minutes}m</span>
                  )}
                </div>
                {d.allergens && d.allergens.length > 0 && (
                  <div className="text-[11px] text-muted">
                    Contains: <span className="font-medium text-ink/70">{d.allergens.join(', ')}</span>
                  </div>
                )}
                {d.safe_for_user === false && d.safety_note && (
                  <div className="text-[11px] font-medium text-red-600">{d.safety_note}</div>
                )}
              </div>

              <div className="shrink-0">
                {qty > 0 ? (
                  <div className="flex items-center gap-1 rounded-full border border-accent bg-accent-soft px-1.5 py-1">
                    <button
                      disabled={busy}
                      onClick={() => void updateQty(d.id, qty - 1)}
                      className="flex h-6 w-6 items-center justify-center rounded-full bg-white text-accent hover:bg-accent hover:text-white transition-colors"
                      aria-label="Decrease quantity"
                    >
                      <Minus className="h-3 w-3" />
                    </button>
                    <span className="w-6 text-center text-xs font-bold text-accent">{qty}</span>
                    <button
                      disabled={disabled}
                      onClick={() => void updateQty(d.id, qty + 1)}
                      className="flex h-6 w-6 items-center justify-center rounded-full bg-white text-accent hover:bg-accent hover:text-white transition-colors disabled:opacity-40"
                      aria-label="Increase quantity"
                    >
                      <Plus className="h-3 w-3" />
                    </button>
                  </div>
                ) : (
                  <button
                    disabled={disabled}
                    onClick={() => void addItem(d.id, 1)}
                    className="rounded-full border border-accent/40 bg-white px-5 py-1.5 text-xs font-bold text-accent hover:bg-accent hover:text-white disabled:opacity-40 transition-colors"
                  >
                    + Add
                  </button>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {/* Sticky Bottom Cart Bar */}
      {cart && cart.item_count > 0 && (
        <div className="fixed bottom-5 left-4 right-24 z-30 mx-auto max-w-xl">
          <button
            onClick={() => setDrawerOpen(true)}
            className="flex w-full items-center justify-between rounded-full bg-ink px-5 py-3 text-sm font-semibold text-cream shadow-2xl hover:bg-ink/90 transition-colors"
          >
            <span className="inline-flex items-center gap-2">
              <ShoppingBag className="h-4 w-4 text-accent" />
              {cart.item_count} item{cart.item_count === 1 ? '' : 's'} · ₹{cart.total_amount}
            </span>
            <span className="text-accent">View Cart →</span>
          </button>
        </div>
      )}
    </div>
  )
}
