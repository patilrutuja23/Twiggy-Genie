import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Clock, Package, Store } from 'lucide-react'
import { api } from '../api'
import type { Order } from '../types'

const STATUS_STYLE: Record<string, string> = {
  PLACED: 'bg-accent-soft text-accent',
  ACCEPTED: 'bg-blue-50 text-blue-700',
  PREPARING: 'bg-amberwarm-soft text-amberwarm',
  OUT_FOR_DELIVERY: 'bg-purple-50 text-purple-700',
  DELIVERED: 'bg-leaf-soft text-leaf',
  CANCELLED: 'bg-red-50 text-red-700',
}

export const OrdersPage: React.FC = () => {
  const [orders, setOrders] = useState<Order[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .listOrders()
      .then((res) => setOrders(res.orders))
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load orders'))
      .finally(() => setLoading(false))
  }, [])

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6">
      <div className="mb-6 flex items-end justify-between">
        <div>
          <h1 className="font-display text-3xl font-bold text-ink">Order History</h1>
          <p className="mt-1 text-sm text-muted">Track active deliveries or review past Twiggy Genie orders.</p>
        </div>
        <Link
          to="/genie"
          className="rounded-full bg-accent px-4 py-2 text-xs font-semibold text-white shadow-lift hover:bg-accent-hover"
        >
          New Order
        </Link>
      </div>

      {loading && <div className="py-16 text-center text-sm text-muted">Loading orders…</div>}
      {error && <div className="rounded-2xl bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

      {!loading && !error && orders.length === 0 && (
        <div className="rounded-3xl border border-ink/10 bg-white p-12 text-center shadow-card">
          <Package className="mx-auto h-10 w-10 text-muted" />
          <h2 className="mt-3 font-display text-lg font-bold text-ink">No orders yet</h2>
          <p className="mt-1 text-sm text-muted">Ask Genie to recommend safe, fast meals near you.</p>
          <Link
            to="/genie"
            className="mt-5 inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-semibold text-cream"
          >
            Open Genie Chat <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      )}

      <div className="space-y-4">
        {orders.map((o) => (
          <Link
            key={o.order_id}
            to={`/orders/${o.order_id}`}
            className="block rounded-2xl border border-ink/10 bg-white p-5 shadow-card transition-transform hover:-translate-y-0.5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="font-mono text-sm font-bold text-ink">{o.order_id}</span>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                    STATUS_STYLE[o.status] || 'bg-sand text-ink'
                  }`}
                >
                  {o.status.replace(/_/g, ' ')}
                </span>
              </div>
              <span className="font-display text-base font-bold text-ink">₹{o.total_amount}</span>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-muted">
              <span className="inline-flex items-center gap-1.5 font-medium text-ink/80">
                <Store className="h-3.5 w-3.5 text-accent" />
                {o.restaurant?.name || o.restaurant?.id}
              </span>
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5" /> ~{o.eta_minutes} min ETA
              </span>
              <span>{o.items.length} item(s)</span>
            </div>
          </Link>
        ))}
      </div>
    </div>
  )
}
