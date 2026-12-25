import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  Clock,
  Lock,
  Minus,
  Plus,
  ShieldAlert,
  ShoppingBag,
  Store,
  Trash2,
  X,
} from 'lucide-react'
import { useCart } from '../context/CartContext'
import { DietDot } from './Badges'

export const CartDrawer: React.FC = () => {
  const navigate = useNavigate()
  const {
    cart,
    busy,
    error,
    preview,
    drawerOpen,
    setDrawerOpen,
    setPreviewDirect,
    clearError,
    updateQty,
    clearCart,
    requestPreview,
    placeOrder,
  } = useCart()
  const [highValChecked, setHighValChecked] = useState(false)

  if (!drawerOpen) return null

  const handleConfirm = async () => {
    if (!preview) return
    if (preview.requires_high_value_confirm && !highValChecked) return
    const order = await placeOrder(
      preview.confirmation_id,
      preview.requires_high_value_confirm && highValChecked
    )
    if (order) {
      setHighValChecked(false)
      setDrawerOpen(false)
      navigate(`/orders/${order.order_id}`)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-ink/40 backdrop-blur-sm">
      <div className="flex h-full w-full max-w-md flex-col bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-ink/10 px-5 py-4">
          <div className="flex items-center gap-2">
            <ShoppingBag className="h-5 w-5 text-accent" />
            <h2 className="font-display text-lg font-bold text-ink">Your Cart</h2>
            {cart && cart.item_count > 0 && (
              <span className="rounded-full bg-accent-soft px-2 py-0.5 text-xs font-bold text-accent">
                {cart.item_count}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            {cart && cart.item_count > 0 && (
              <button
                onClick={() => void clearCart()}
                disabled={busy}
                className="rounded-full p-1.5 text-muted hover:bg-red-50 hover:text-red-600 transition-colors"
                title="Clear cart"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            )}
            <button
              onClick={() => {
                clearError()
                setDrawerOpen(false)
              }}
              className="rounded-full p-1.5 text-muted hover:bg-sand hover:text-ink transition-colors"
              aria-label="Close cart"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {error && (
          <div className="mx-5 mt-3 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="flex-1 overflow-y-auto px-5 py-4">
          {!cart || cart.items.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center py-12 text-center">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-sand text-muted">
                <ShoppingBag className="h-7 w-7" />
              </div>
              <p className="mt-3 text-sm font-semibold text-ink">Your cart is empty</p>
              <p className="mt-1 max-w-[230px] text-xs text-muted">
                Browse restaurants to add dishes manually, or ask the Genie chatbot in the bottom-right corner.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              {cart.restaurant && (
                <div className="rounded-2xl border border-ink/10 bg-cream p-3.5">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 text-sm font-bold text-ink">
                      <Store className="h-4 w-4 text-accent" />
                      <span>{cart.restaurant.name}</span>
                    </div>
                    <span className="text-[11px] font-medium text-muted">{cart.restaurant.id}</span>
                  </div>
                  <div className="mt-1 flex items-center gap-3 text-xs text-muted">
                    <span>{cart.restaurant.cuisine}</span>
                    {cart.eta_minutes && (
                      <span className="inline-flex items-center gap-1 font-medium text-ink/80">
                        <Clock className="h-3.5 w-3.5 text-accent" /> ~{cart.eta_minutes} min
                      </span>
                    )}
                  </div>
                </div>
              )}

              <div className="space-y-2.5">
                {cart.items.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-start justify-between gap-3 rounded-2xl border border-ink/10 bg-white p-3.5"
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
                          disabled={busy}
                          onClick={() => void updateQty(item.dish_id, item.quantity - 1)}
                          className="flex h-6 w-6 items-center justify-center rounded-full hover:bg-white text-ink"
                          aria-label="Decrease quantity"
                        >
                          <Minus className="h-3 w-3" />
                        </button>
                        <span className="w-5 text-center text-xs font-bold">{item.quantity}</span>
                        <button
                          disabled={busy}
                          onClick={() => void updateQty(item.dish_id, item.quantity + 1)}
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

            {preview ? (
              <div className="rounded-2xl border border-accent/30 bg-white p-3.5 shadow-sm space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold text-accent">
                    <Lock className="h-3.5 w-3.5" /> Ready to Place
                  </span>
                  <span className="font-mono text-[10px] text-muted">
                    {preview.confirmation_id.slice(0, 12)}…
                  </span>
                </div>
                <div className="text-[11px] text-muted">
                  ETA ~{preview.eta_minutes} min · {preview.distance_km} km (
                  {preview.distance_source.replace(/_/g, ' ')})
                </div>

                {preview.requires_high_value_confirm && (
                  <label className="flex cursor-pointer items-start gap-2 rounded-xl bg-amberwarm-soft p-2 text-[11px] font-medium text-amberwarm">
                    <input
                      type="checkbox"
                      checked={highValChecked}
                      onChange={(e) => setHighValChecked(e.target.checked)}
                      className="mt-0.5 accent-accent"
                    />
                    <span>I explicitly approve this order exceeding ₹2,000 (₹{preview.total_amount}).</span>
                  </label>
                )}

                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setPreviewDirect(null)
                      setHighValChecked(false)
                    }}
                    className="rounded-full border border-ink/15 bg-white py-2 text-xs font-semibold text-ink hover:bg-sand"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    disabled={busy || (preview.requires_high_value_confirm && !highValChecked)}
                    onClick={() => void handleConfirm()}
                    className="rounded-full bg-accent py-2 text-xs font-semibold text-white shadow-lift hover:bg-accent-hover disabled:opacity-50"
                  >
                    Confirm &amp; Place
                  </button>
                </div>
              </div>
            ) : (
              <button
                type="button"
                disabled={busy}
                onClick={() => void requestPreview()}
                className="w-full rounded-full bg-accent py-3 text-sm font-semibold text-white shadow-lift hover:bg-accent-hover disabled:opacity-60 transition-colors"
              >
                Preview &amp; Checkout (₹{cart.total_amount})
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
