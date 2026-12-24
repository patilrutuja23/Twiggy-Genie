import React, { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  FastForward,
  MapPin,
  Store,
  XCircle,
} from 'lucide-react'
import { api } from '../api'
import type { Order } from '../types'

const STAGES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'] as const

export const OrderTrackingPage: React.FC = () => {
  const { id } = useParams<{ id: string }>()
  const [order, setOrder] = useState<Order | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const loadOrder = async () => {
    if (!id) return
    try {
      const o = await api.getOrder(id)
      setOrder(o)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Order not found')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadOrder()
  }, [id])

  const handleAdvance = async () => {
    if (!order) return
    setBusy(true)
    setError(null)
    try {
      const updated = await api.advanceOrder(order.order_id)
      setOrder(updated)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cannot advance status')
    } finally {
      setBusy(false)
    }
  }

  const handleCancel = async () => {
    if (!order) return
    setBusy(true)
    setError(null)
    try {
      const updated = await api.cancelOrder(order.order_id, 'Cancelled from live tracking page')
      setOrder(updated)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cannot cancel order')
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <div className="py-16 text-center text-sm text-muted">Loading order…</div>
  if (!order) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <p className="text-sm text-red-700">{error || 'Order not found'}</p>
        <Link to="/orders" className="mt-4 inline-block text-sm font-semibold text-accent hover:underline">
          ← Back to orders
        </Link>
      </div>
    )
  }

  const currentIdx = STAGES.indexOf(order.status as (typeof STAGES)[number])
  const isCancelled = order.status === 'CANCELLED'

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6 space-y-6">
      <Link to="/orders" className="inline-flex items-center gap-1.5 text-xs font-semibold text-muted hover:text-ink">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to orders
      </Link>

      <div className="rounded-3xl border border-ink/10 bg-white p-6 shadow-card sm:p-8 space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-ink/5 pb-5">
          <div>
            <div className="font-mono text-xs font-bold text-accent">{order.order_id}</div>
            <h1 className="mt-1 font-display text-2xl font-bold text-ink">
              {isCancelled ? 'Order Cancelled' : order.status.replace(/_/g, ' ')}
            </h1>
            <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-muted">
              <span className="inline-flex items-center gap-1.5">
                <Store className="h-3.5 w-3.5 text-accent" />
                {order.restaurant?.name || order.restaurant?.id}
              </span>
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5" /> ~{order.eta_minutes} min ETA ({order.distance_km} km)
              </span>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            {order.next_status && (
              <button
                onClick={handleAdvance}
                disabled={busy}
                className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-2 text-xs font-semibold text-cream hover:bg-ink/90 disabled:opacity-50"
              >
                <FastForward className="h-3.5 w-3.5" /> Simulate → {order.next_status.replace(/_/g, ' ')}
              </button>
            )}
            {order.can_cancel && (
              <button
                onClick={handleCancel}
                disabled={busy}
                className="inline-flex items-center gap-1.5 rounded-full border border-red-200 bg-red-50 px-4 py-2 text-xs font-semibold text-red-700 hover:bg-red-100 disabled:opacity-50"
              >
                <XCircle className="h-3.5 w-3.5" /> Cancel Order
              </button>
            )}
          </div>
        </div>

        {error && <div className="rounded-xl bg-red-50 px-4 py-2.5 text-xs text-red-700">{error}</div>}

        {/* Stage Timeline */}
        {isCancelled ? (
          <div className="flex items-center gap-3 rounded-2xl bg-red-50 p-4 text-sm text-red-700">
            <XCircle className="h-5 w-5 shrink-0" />
            <div>
              <div className="font-bold">Cancelled</div>
              <div className="text-xs">{order.cancelled_reason || 'Cancelled by user.'}</div>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-5 gap-2">
            {STAGES.map((stage, idx) => {
              const done = idx <= currentIdx
              return (
                <div key={stage} className="text-center">
                  <div
                    className={`mx-auto flex h-8 w-8 items-center justify-center rounded-full text-xs font-bold ${
                      done ? 'bg-leaf text-white' : 'bg-sand text-muted'
                    }`}
                  >
                    {done ? <CheckCircle2 className="h-4 w-4" /> : idx + 1}
                  </div>
                  <div
                    className={`mt-2 text-[10px] font-semibold leading-tight ${
                      done ? 'text-ink' : 'text-muted'
                    }`}
                  >
                    {stage.replace(/_/g, ' ')}
                  </div>
                </div>
              )
            })}
          </div>
        )}

        {/* Delivery & Items */}
        <div className="grid gap-6 border-t border-ink/5 pt-5 sm:grid-cols-2">
          <div>
            <h2 className="text-xs font-bold uppercase tracking-wider text-muted">Items</h2>
            <div className="mt-3 space-y-2 text-sm">
              {order.items.map((item) => (
                <div key={item.dish_id} className="flex justify-between">
                  <span className="text-ink">
                    {item.quantity}× {item.name}
                  </span>
                  <span className="font-semibold">₹{item.line_total}</span>
                </div>
              ))}
              <div className="border-t border-ink/10 pt-2 space-y-1 text-xs text-muted">
                <div className="flex justify-between"><span>Subtotal</span><span>₹{order.subtotal}</span></div>
                <div className="flex justify-between"><span>Delivery fee</span><span>₹{order.delivery_fee}</span></div>
                <div className="flex justify-between"><span>Taxes (5%)</span><span>₹{order.taxes}</span></div>
                <div className="flex justify-between text-sm font-bold text-ink pt-1">
                  <span>Total</span><span>₹{order.total_amount}</span>
                </div>
              </div>
            </div>
          </div>

          <div className="space-y-4">
            <div>
              <h2 className="text-xs font-bold uppercase tracking-wider text-muted">Delivery Address</h2>
              <div className="mt-2 flex items-start gap-2 text-sm text-ink">
                <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                <span>
                  {order.delivery_address} ({order.delivery_city})
                </span>
              </div>
              <div className="mt-1 text-[11px] text-muted">
                Distance source: {order.distance_source.replace(/_/g, ' ')}
              </div>
            </div>

            <div>
              <h2 className="text-xs font-bold uppercase tracking-wider text-muted">Status Log</h2>
              <div className="mt-2 space-y-2 text-xs">
                {order.status_history.map((h, i) => (
                  <div key={i} className="flex items-start justify-between gap-2 text-ink/80">
                    <span>
                      <strong className="text-ink">{h.status}</strong> — {h.note}
                    </span>
                    <span className="shrink-0 text-[10px] text-muted">
                      {new Date(h.at).toLocaleTimeString()}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
