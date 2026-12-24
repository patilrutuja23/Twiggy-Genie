import React, { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Lock,
  Minus,
  Plus,
  Send,
  ShieldAlert,
  ShoppingBag,
  Sparkles,
  Star,
  Store,
  Trash2,
  Wrench,
  X,
} from 'lucide-react'
import { api, streamGenieChat } from '../api'
import { DietDot, SafetyPill, SpiceBadge } from '../components/Badges'
import { useAuth } from '../context/AuthContext'
import type { Cart, ChatTurn, Dish, OrderPreview, Restaurant, ToolTraceEntry } from '../types'

const QUICK_PROMPTS = [
  'Find spicy veg food under ₹400 arriving in 35 mins',
  'Show me open restaurants in my city',
  'Suggest something light and safe for my diet',
  'Preview my order',
]

// Safe lightweight inline formatter for **bold** and `code` (zero HTML injection risk).
const renderFormattedText = (text: string) => {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={idx} className="font-semibold">
          {part.slice(2, -2)}
        </strong>
      )
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code key={idx} className="rounded bg-sand px-1 py-0.5 font-mono text-[12px]">
          {part.slice(1, -1)}
        </code>
      )
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>
  })
}

export const GenieChatPage: React.FC = () => {
  const { user } = useAuth()
  const [turns, setTurns] = useState<ChatTurn[]>([
    {
      id: 'welcome',
      role: 'assistant',
      content: `Hi! I'm **Genie**, your Twiggy AI ordering assistant for **${user?.city || 'your city'}**.\n\nYour guardrails are active (**${user?.diet || 'veg'}** diet${
        user?.allergens?.length ? `, blocking **${user.allergens.join(', ')}**` : ''
      }${user?.default_budget ? `, default budget **₹${user.default_budget}**` : ''}). Tell me what you're craving, or ask me to browse open restaurants, swap dishes, or preview your cart!`,
    },
  ])
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [cart, setCart] = useState<Cart | null>(null)
  const [cartError, setCartError] = useState<string | null>(null)
  const [cartBusy, setCartBusy] = useState(false)
  const [activePreview, setActivePreview] = useState<OrderPreview | null>(null)
  const [highValChecked, setHighValChecked] = useState(false)
  const [expandedTrace, setExpandedTrace] = useState<Record<string, boolean>>({})
  const [mobileCartOpen, setMobileCartOpen] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)

  const loadCart = async () => {
    try {
      const c = await api.getCart()
      setCart(c)
    } catch {
      // ignore initial error
    }
  }

  useEffect(() => {
    void loadCart()
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [turns, streaming])

  const sendMessage = async (
    text: string,
    opts?: { confirmationId?: string; highValueConfirmed?: boolean }
  ) => {
    const trimmed = text.trim()
    if (!trimmed || streaming) return

    setCartError(null)
    const userTurnId = `u_${Date.now()}`
    const botTurnId = `a_${Date.now() + 1}`

    const history = turns
      .filter((t) => t.id !== 'welcome' && (t.role === 'user' || t.content))
      .slice(-12)
      .map((t) => ({ role: t.role, content: t.content }))

    setTurns((prev) => [
      ...prev,
      { id: userTurnId, role: 'user', content: trimmed },
      { id: botTurnId, role: 'assistant', content: '', toolTrace: [] },
    ])
    setInput('')
    setStreaming(true)

    const traceMap = new Map<string, ToolTraceEntry>()
    let traceCounter = 0

    try {
      await streamGenieChat(
        {
          message: trimmed,
          history,
          confirmation_id: opts?.confirmationId,
          high_value_confirmed: opts?.highValueConfirmed,
        },
        (event, data) => {
          setTurns((prev) =>
            prev.map((turn) => {
              if (turn.id !== botTurnId) return turn

              if (event === 'tool_call') {
                traceCounter += 1
                const id = `${botTurnId}_t_${traceCounter}`
                traceMap.set(data.name + traceCounter, {
                  id,
                  name: data.name,
                  args: data.args || {},
                })
                return { ...turn, toolTrace: Array.from(traceMap.values()) }
              }

              if (event === 'tool_result') {
                const entries = Array.from(traceMap.values())
                const pending = [...entries].reverse().find((e) => e.name === data.name && e.ok === undefined)
                if (pending) {
                  pending.ok = data.ok
                  pending.summary = data.summary
                  pending.error = data.error
                }
                return { ...turn, toolTrace: Array.from(traceMap.values()) }
              }

              if (event === 'cards') {
                return {
                  ...turn,
                  restaurants: data.restaurants ?? turn.restaurants,
                  dishes: data.dishes ?? turn.dishes,
                }
              }

              if (event === 'cart' && data.cart) {
                setCart(data.cart)
                return turn
              }

              if (event === 'preview' && data.preview) {
                setActivePreview(data.preview)
                setHighValChecked(false)
                return { ...turn, preview: data.preview }
              }

              if (event === 'order' && data.order) {
                if (opts?.confirmationId) setActivePreview(null)
                return { ...turn, order: data.order }
              }

              if (event === 'token') {
                return { ...turn, content: turn.content + (data.text || '') }
              }

              if (event === 'meta') {
                return { ...turn, meta: data }
              }

              if (event === 'error') {
                return { ...turn, error: data.message || 'Unknown error' }
              }

              return turn
            })
          )
        }
      )
    } catch (err) {
      setTurns((prev) =>
        prev.map((turn) =>
          turn.id === botTurnId
            ? { ...turn, error: err instanceof Error ? err.message : 'Streaming failed' }
            : turn
        )
      )
    } finally {
      setStreaming(false)
      void loadCart()
    }
  }

  const handleAddDish = async (dish: Dish) => {
    setCartError(null)
    setCartBusy(true)
    try {
      const updated = await api.addToCart(dish.id, 1, false)
      setCart(updated)
      setActivePreview(null)
    } catch (err) {
      setCartError(err instanceof Error ? err.message : 'Could not add dish')
    } finally {
      setCartBusy(false)
    }
  }

  const handleQty = async (dishId: string, nextQty: number) => {
    setCartError(null)
    setCartBusy(true)
    try {
      const updated = await api.updateCartItem(dishId, nextQty)
      setCart(updated)
      setActivePreview(null)
    } catch (err) {
      setCartError(err instanceof Error ? err.message : 'Could not update quantity')
    } finally {
      setCartBusy(false)
    }
  }

  const handleClearCart = async () => {
    setCartError(null)
    setCartBusy(true)
    try {
      const updated = await api.clearCart()
      setCart(updated)
      setActivePreview(null)
    } catch (err) {
      setCartError(err instanceof Error ? err.message : 'Could not clear cart')
    } finally {
      setCartBusy(false)
    }
  }

  const handlePreview = async () => {
    setCartError(null)
    setCartBusy(true)
    try {
      const preview = await api.previewOrder()
      setActivePreview(preview)
      setHighValChecked(false)
      setCart(preview.cart)
    } catch (err) {
      setCartError(err instanceof Error ? err.message : 'Could not preview order')
    } finally {
      setCartBusy(false)
    }
  }

  const handleConfirmPlaceOrder = async () => {
    if (!activePreview) return
    if (activePreview.requires_high_value_confirm && !highValChecked) {
      setCartError('Please check the high-value confirmation box for orders exceeding ₹2,000.')
      return
    }
    const cid = activePreview.confirmation_id
    const hv = activePreview.requires_high_value_confirm && highValChecked
    setActivePreview(null)
    setHighValChecked(false)
    setMobileCartOpen(false)
    await sendMessage(`Confirm and place order (${cid.slice(0, 12)}…)`, {
      confirmationId: cid,
      highValueConfirmed: hv,
    })
  }

  const renderCartBody = () => (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-ink/10 px-5 py-4">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-4 w-4 text-accent" />
          <h2 className="font-display text-base font-bold text-ink">Live Cart</h2>
          {cart && cart.item_count > 0 && (
            <span className="rounded-full bg-accent-soft px-2 py-0.5 text-xs font-bold text-accent">
              {cart.item_count}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {cart && cart.item_count > 0 && (
            <button
              onClick={handleClearCart}
              disabled={cartBusy}
              className="text-xs font-medium text-muted hover:text-red-600 transition-colors"
              title="Clear cart"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          )}
          <button
            onClick={() => setMobileCartOpen(false)}
            className="rounded-full p-1 text-muted hover:bg-sand lg:hidden"
            aria-label="Close cart"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {cartError && (
        <div className="mx-4 mt-3 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>{cartError}</span>
        </div>
      )}

      <div className="flex-1 overflow-y-auto px-5 py-4">
        {!cart || cart.items.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center py-12 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-sand text-muted">
              <ShoppingBag className="h-6 w-6" />
            </div>
            <p className="mt-3 text-sm font-semibold text-ink">Your cart is empty</p>
            <p className="mt-1 max-w-[200px] text-xs text-muted">
              Ask Genie for dishes or click “Add” on any restaurant recommendation.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {cart.restaurant && (
              <div className="rounded-2xl border border-ink/10 bg-cream p-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-xs font-bold text-ink">
                    <Store className="h-3.5 w-3.5 text-accent" />
                    <span>{cart.restaurant.name}</span>
                  </div>
                  <span className="text-[11px] font-medium text-muted">{cart.restaurant.id}</span>
                </div>
                <div className="mt-1 flex items-center gap-3 text-[11px] text-muted">
                  <span>{cart.restaurant.cuisine}</span>
                  {cart.eta_minutes && (
                    <span className="inline-flex items-center gap-1 text-ink/80">
                      <Clock className="h-3 w-3 text-accent" /> ~{cart.eta_minutes} min
                    </span>
                  )}
                </div>
              </div>
            )}

            <div className="space-y-2.5">
              {cart.items.map((item) => (
                <div
                  key={item.id}
                  className="flex items-start justify-between gap-3 rounded-2xl border border-ink/10 bg-white p-3"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <DietDot vegType={item.veg_type} jainFriendly={item.jain_friendly} />
                      <span className="truncate text-sm font-semibold text-ink">{item.name}</span>
                    </div>
                    <div className="mt-1 text-[11px] text-muted">
                      ₹{item.unit_price} each · {item.dish_id}
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1.5">
                    <div className="flex items-center gap-1 rounded-full border border-ink/15 bg-cream px-1 py-0.5">
                      <button
                        disabled={cartBusy}
                        onClick={() => handleQty(item.dish_id, item.quantity - 1)}
                        className="flex h-6 w-6 items-center justify-center rounded-full hover:bg-white text-ink"
                        aria-label="Decrease quantity"
                      >
                        <Minus className="h-3 w-3" />
                      </button>
                      <span className="w-5 text-center text-xs font-bold">{item.quantity}</span>
                      <button
                        disabled={cartBusy}
                        onClick={() => handleQty(item.dish_id, item.quantity + 1)}
                        className="flex h-6 w-6 items-center justify-center rounded-full hover:bg-white text-ink"
                        aria-label="Increase quantity"
                      >
                        <Plus className="h-3 w-3" />
                      </button>
                    </div>
                    <div className="text-xs font-bold text-ink">₹{item.line_total}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {cart && cart.items.length > 0 && (
        <div className="border-t border-ink/10 bg-cream/60 px-5 py-4 space-y-3">
          <div className="space-y-1.5 text-xs">
            <div className="flex justify-between text-muted">
              <span>Subtotal</span>
              <span className="font-medium text-ink">₹{cart.subtotal}</span>
            </div>
            <div className="flex justify-between text-muted">
              <span>Delivery fee</span>
              <span className="font-medium text-ink">₹{cart.delivery_fee}</span>
            </div>
            <div className="flex justify-between text-muted">
              <span>Taxes (5%)</span>
              <span className="font-medium text-ink">₹{cart.taxes}</span>
            </div>
            <div className="flex justify-between border-t border-ink/10 pt-2 text-sm font-bold text-ink">
              <span>Total</span>
              <span>₹{cart.total_amount}</span>
            </div>
          </div>

          {cart.requires_high_value_confirm && (
            <div className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amberwarm-soft px-3 py-2 text-[11px] text-amberwarm">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>Exceeds ₹2,000 — requires secondary explicit approval before placing.</span>
            </div>
          )}

          {activePreview ? (
            <div className="rounded-2xl border border-accent/30 bg-white p-3.5 shadow-sm space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-accent">
                  <Lock className="h-3.5 w-3.5" /> Order Preview Ready
                </span>
                <span className="font-mono text-[10px] text-muted">
                  {activePreview.confirmation_id.slice(0, 12)}…
                </span>
              </div>
              <div className="text-[11px] text-muted">
                ETA ~{activePreview.eta_minutes} min · {activePreview.distance_km} km (
                {activePreview.distance_source.replace(/_/g, ' ')})
              </div>

              {activePreview.requires_high_value_confirm && (
                <label className="flex cursor-pointer items-start gap-2 rounded-xl bg-amberwarm-soft p-2 text-[11px] font-medium text-amberwarm">
                  <input
                    type="checkbox"
                    checked={highValChecked}
                    onChange={(e) => setHighValChecked(e.target.checked)}
                    className="mt-0.5 accent-accent"
                  />
                  <span>I explicitly approve placing this high-value order of ₹{activePreview.total_amount} (&gt; ₹2,000).</span>
                </label>
              )}

              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setActivePreview(null)}
                  className="rounded-full border border-ink/15 bg-white py-2 text-xs font-semibold text-ink hover:bg-sand"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={cartBusy || streaming}
                  onClick={handleConfirmPlaceOrder}
                  className="rounded-full bg-accent py-2 text-xs font-semibold text-white shadow-lift hover:bg-accent-hover disabled:opacity-50"
                >
                  Confirm &amp; Place
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              disabled={cartBusy}
              onClick={handlePreview}
              className="w-full rounded-full bg-ink py-2.5 text-sm font-semibold text-cream hover:bg-ink/90 disabled:opacity-60 transition-colors"
            >
              Preview Order (₹{cart.total_amount})
            </button>
          )}
        </div>
      )}
    </div>
  )

  return (
    <div className="mx-auto flex h-[calc(100vh-4rem)] max-w-7xl overflow-hidden">
      {/* Main Chat Pane */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Chat Sub-header */}
        <div className="flex items-center justify-between border-b border-ink/10 bg-white/60 px-4 py-2.5 sm:px-6">
          <div className="flex items-center gap-2 text-xs text-muted">
            <span className="h-2 w-2 rounded-full bg-leaf" />
            <span className="font-semibold text-ink">Genie AI</span>
            <span>·</span>
            <span>MCP Streamable HTTP</span>
            {user?.allergens && user.allergens.length > 0 && (
              <>
                <span className="hidden sm:inline">·</span>
                <span className="hidden rounded-full bg-red-50 px-2 py-0.5 text-[11px] font-medium text-red-700 sm:inline">
                  Blocking: {user.allergens.join(', ')}
                </span>
              </>
            )}
          </div>
          <button
            onClick={() => setMobileCartOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-full bg-ink px-3 py-1.5 text-xs font-semibold text-cream lg:hidden"
          >
            <ShoppingBag className="h-3.5 w-3.5" />
            Cart ({cart?.item_count || 0})
          </button>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 space-y-5">
          {turns.map((turn) => (
            <div
              key={turn.id}
              className={`flex ${turn.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-[92%] sm:max-w-[84%] space-y-3 ${
                  turn.role === 'user' ? 'items-end flex flex-col' : ''
                }`}
              >
                {/* Visible MCP Tool-Call Trace */}
                {turn.toolTrace && turn.toolTrace.length > 0 && (
                  <div className="w-full rounded-2xl border border-ink/10 bg-white overflow-hidden">
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedTrace((prev) => ({ ...prev, [turn.id]: !prev[turn.id] }))
                      }
                      className="flex w-full items-center justify-between px-3.5 py-2 text-xs font-semibold text-ink/80 hover:bg-sand/50"
                    >
                      <span className="inline-flex items-center gap-1.5">
                        <Wrench className="h-3.5 w-3.5 text-accent" />
                        MCP Tool Trace ({turn.toolTrace.length} call
                        {turn.toolTrace.length === 1 ? '' : 's'})
                      </span>
                      {expandedTrace[turn.id] ? (
                        <ChevronUp className="h-3.5 w-3.5" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5" />
                      )}
                    </button>
                    {expandedTrace[turn.id] !== false && (
                      <div className="border-t border-ink/5 bg-cream/60 px-3.5 py-2 space-y-1.5 font-mono text-[11px]">
                        {turn.toolTrace.map((t) => (
                          <div key={t.id} className="flex flex-col gap-0.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className={t.ok === false ? 'text-red-600' : 'text-leaf'}>
                                {t.ok === undefined ? '⋯' : t.ok ? '✓' : '✗'} {t.name}(
                                {JSON.stringify(t.args)})
                              </span>
                            </div>
                            {t.summary && (
                              <span className="pl-4 text-[10px] text-muted">{t.summary}</span>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Bubble */}
                {(turn.content || (turn.role === 'assistant' && streaming && !turn.error)) && (
                  <div
                    className={`rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                      turn.role === 'user'
                        ? 'rounded-tr-sm bg-ink text-cream'
                        : 'rounded-tl-sm border border-ink/10 bg-white text-ink shadow-sm'
                    }`}
                  >
                    {turn.content ? (
                      turn.role === 'assistant' ? (
                        renderFormattedText(turn.content)
                      ) : (
                        turn.content
                      )
                    ) : (
                      <span className="inline-flex items-center gap-1 py-1">
                        <span className="typing-dot h-2 w-2 rounded-full bg-accent" />
                        <span className="typing-dot h-2 w-2 rounded-full bg-accent" />
                        <span className="typing-dot h-2 w-2 rounded-full bg-accent" />
                      </span>
                    )}
                  </div>
                )}

                {/* Error */}
                {turn.error && (
                  <div className="flex items-start gap-2 rounded-2xl border border-amber-300 bg-amberwarm-soft px-4 py-3 text-xs text-amberwarm">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{turn.error}</span>
                  </div>
                )}

                {/* Restaurant Result Cards */}
                {turn.restaurants && turn.restaurants.length > 0 && (
                  <div className="grid gap-3 sm:grid-cols-2">
                    {turn.restaurants.slice(0, 6).map((r: Restaurant) => (
                      <div
                        key={r.id}
                        className="rounded-2xl border border-ink/10 bg-white p-3.5 shadow-sm"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <div className="text-sm font-bold text-ink">{r.name}</div>
                            <div className="text-[11px] text-muted">
                              {r.cuisine} · {r.city} · {r.id}
                            </div>
                          </div>
                          <div className="inline-flex items-center gap-1 rounded-full bg-leaf-soft px-2 py-0.5 text-[11px] font-bold text-leaf">
                            <Star className="h-3 w-3 fill-leaf" /> {r.rating}
                          </div>
                        </div>
                        <div className="mt-2 flex items-center justify-between text-[11px] text-muted">
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3 w-3 text-accent" /> ~{r.eta_minutes} min
                          </span>
                          <span
                            className={`font-semibold ${
                              r.is_open ? 'text-leaf' : 'text-red-600'
                            }`}
                          >
                            {r.is_open ? 'Open' : 'Closed'}
                          </span>
                        </div>
                        {r.sample_dishes && r.sample_dishes.length > 0 && (
                          <div className="mt-2.5 space-y-1.5 border-t border-ink/5 pt-2.5">
                            {r.sample_dishes.slice(0, 2).map((d) => (
                              <div
                                key={d.id}
                                className="flex items-center justify-between gap-2 text-xs"
                              >
                                <div className="min-w-0 flex items-center gap-1.5">
                                  <DietDot vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                                  <span className="truncate font-medium text-ink">{d.name}</span>
                                </div>
                                <button
                                  onClick={() => handleAddDish(d)}
                                  disabled={!r.is_open || d.safe_for_user === false || cartBusy}
                                  className="shrink-0 rounded-full border border-accent/30 bg-accent-soft px-2.5 py-0.5 text-[11px] font-bold text-accent hover:bg-accent hover:text-white disabled:opacity-40 transition-colors"
                                >
                                  + ₹{d.price}
                                </button>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {/* Dish Result Cards */}
                {turn.dishes && turn.dishes.length > 0 && (
                  <div className="grid gap-2.5 sm:grid-cols-2">
                    {turn.dishes.slice(0, 8).map((d: Dish) => (
                      <div
                        key={d.id}
                        className="flex flex-col justify-between rounded-2xl border border-ink/10 bg-white p-3 shadow-sm"
                      >
                        <div>
                          <div className="flex items-start justify-between gap-2">
                            <div className="flex items-center gap-1.5 min-w-0">
                              <DietDot vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                              <span className="truncate text-sm font-semibold text-ink">
                                {d.name}
                              </span>
                            </div>
                            <span className="shrink-0 font-display text-sm font-bold text-ink">
                              ₹{d.price}
                            </span>
                          </div>
                          <div className="mt-2 flex flex-wrap items-center gap-1.5">
                            <SpiceBadge level={d.spice_level} />
                            <SafetyPill safe={d.safe_for_user} note={d.safety_note} />
                            {d.allergens && d.allergens.length > 0 && (
                              <span className="rounded-full bg-sand px-2 py-0.5 text-[10px] font-medium text-muted">
                                {d.allergens.join(', ')}
                              </span>
                            )}
                          </div>
                        </div>
                        <div className="mt-2.5 flex items-center justify-between border-t border-ink/5 pt-2 text-[11px]">
                          <span className="text-muted">
                            {d.id} · ~{d.eta_minutes ?? d.prep_minutes}m
                          </span>
                          <button
                            onClick={() => handleAddDish(d)}
                            disabled={d.safe_for_user === false || cartBusy}
                            className="rounded-full bg-accent px-3 py-1 font-semibold text-white hover:bg-accent-hover disabled:opacity-40 transition-colors"
                          >
                            Add
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {/* Order Confirmation Banner */}
                {turn.order && (
                  <div className="rounded-2xl border border-leaf/25 bg-leaf-soft p-4 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="inline-flex items-center gap-1.5 font-bold text-leaf">
                        <CheckCircle2 className="h-4 w-4" /> Order {turn.order.order_id}
                      </span>
                      <span className="rounded-full bg-white px-2.5 py-0.5 font-bold text-ink">
                        {turn.order.status}
                      </span>
                    </div>
                    <div className="mt-2 flex items-center justify-between text-ink/80">
                      <span>Total: ₹{turn.order.total_amount} · ETA ~{turn.order.eta_minutes} min</span>
                      <Link
                        to={`/orders/${turn.order.order_id}`}
                        className="font-bold text-accent hover:underline"
                      >
                        Track live →
                      </Link>
                    </div>
                  </div>
                )}

                {turn.meta && (
                  <div className="text-[10px] text-muted">
                    {turn.meta.model} · {turn.meta.tool_calls} tool call(s) · {turn.meta.latency_ms}ms
                  </div>
                )}
              </div>
            </div>
          ))}
          <div ref={endRef} />
        </div>

        {/* Quick prompts + Input */}
        <div className="border-t border-ink/10 bg-white px-4 py-3 sm:px-6">
          <div className="mb-2.5 flex gap-2 overflow-x-auto pb-1">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => sendMessage(q)}
                disabled={streaming}
                className="shrink-0 rounded-full border border-ink/10 bg-cream px-3 py-1 text-xs font-medium text-ink/80 hover:border-accent/40 hover:bg-accent-soft hover:text-accent transition-colors"
              >
                {q}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault()
              void sendMessage(input)
            }}
            className="flex items-center gap-2"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={streaming}
              placeholder="Ask Genie: 'spicy jain lunch under ₹350, no dairy' or 'make it two'…"
              className="flex-1 rounded-full border border-ink/15 bg-cream/60 px-4 py-2.5 text-sm focus:border-accent focus:bg-white focus:outline-none"
            />
            <button
              type="submit"
              disabled={streaming || !input.trim()}
              className="flex h-10 w-10 items-center justify-center rounded-full bg-accent text-white shadow-lift hover:bg-accent-hover disabled:opacity-50 transition-colors"
              aria-label="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>

      {/* Desktop Live Cart Sidebar */}
      <aside className="hidden w-[360px] shrink-0 border-l border-ink/10 bg-white lg:block">
        {renderCartBody()}
      </aside>

      {/* Mobile Cart Drawer */}
      {mobileCartOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-ink/40 backdrop-blur-sm lg:hidden">
          <div className="h-full w-full max-w-sm bg-white shadow-2xl">{renderCartBody()}</div>
        </div>
      )}
    </div>
  )
}
