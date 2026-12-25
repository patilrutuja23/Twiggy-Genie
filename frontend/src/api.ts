import type { Cart, Diet, Order, OrderPreview, Restaurant, UserProfile } from './types'

const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')
const TOKEN_KEY = 'twiggy_genie_jwt'

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setStoredToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  }
  if (token) headers.Authorization = `Bearer ${token}`

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  })

  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') msg = body.detail
      else if (body.detail?.message) msg = body.detail.message
      else if (body.message) msg = body.message
    } catch {
      // ignore parse failure
    }
    throw new Error(msg)
  }

  return res.json() as Promise<T>
}

export const api = {
  signup: (payload: {
    name: string
    email: string
    password: string
    address: string
    city: string
    diet: Diet
    allergens: string[]
    default_budget?: number
  }) => apiRequest<{ token: string; user: UserProfile }>('/api/auth/signup', {
    method: 'POST',
    body: JSON.stringify(payload),
  }),

  login: (payload: { email: string; password: string }) =>
    apiRequest<{ token: string; user: UserProfile }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  evalToken: (payload: { diet: Diet; allergens: string[]; city: string; budget: number }) =>
    apiRequest<{ token: string }>('/api/eval/token', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getMe: () => apiRequest<UserProfile>('/api/auth/me'),

  updateMe: (payload: Partial<Pick<UserProfile, 'name' | 'address' | 'city' | 'diet' | 'allergens' | 'default_budget'>>) =>
    apiRequest<UserProfile>('/api/auth/me', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  searchRestaurants: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') qs.set(k, String(v))
    })
    return apiRequest<{ count: number; restaurants: Restaurant[] }>(`/api/restaurants?${qs.toString()}`)
  },

  smartSearchRestaurants: (q: string, opts?: { city?: string; open_only?: boolean }) => {
    const qs = new URLSearchParams({ q })
    if (opts?.city) qs.set('city', opts.city)
    if (opts?.open_only !== undefined) qs.set('open_only', String(opts.open_only))
    return apiRequest<{
      count: number
      parsed_filters: Record<string, unknown>
      extracted_tags: string[]
      restaurants: Restaurant[]
    }>(`/api/restaurants/smart-search?${qs.toString()}`)
  },

  getMenu: (restaurantId: string) =>
    apiRequest<{ restaurant: Restaurant; total_dishes: number; dishes: import('./types').Dish[] }>(
      `/api/restaurants/${encodeURIComponent(restaurantId)}/menu`
    ),

  getCart: () => apiRequest<Cart>('/api/cart'),

  addToCart: (dish_id: string, quantity = 1, replace_cart = false) =>
    apiRequest<Cart>('/api/cart/items', {
      method: 'POST',
      body: JSON.stringify({ dish_id, quantity, replace_cart }),
    }),

  updateCartItem: (dish_id: string, quantity: number) =>
    apiRequest<Cart>(`/api/cart/items/${encodeURIComponent(dish_id)}`, {
      method: 'PATCH',
      body: JSON.stringify({ quantity }),
    }),

  removeCartItem: (dish_id: string) =>
    apiRequest<Cart>(`/api/cart/items/${encodeURIComponent(dish_id)}`, {
      method: 'DELETE',
    }),

  clearCart: () => apiRequest<Cart>('/api/cart', { method: 'DELETE' }),

  previewOrder: () => apiRequest<OrderPreview>('/api/orders/preview', { method: 'POST' }),

  placeOrder: (confirmation_id: string, high_value_confirmed = false) =>
    apiRequest<Order>('/api/orders', {
      method: 'POST',
      body: JSON.stringify({ confirmation_id, high_value_confirmed }),
    }),

  listOrders: () => apiRequest<{ count: number; orders: Order[] }>('/api/orders'),

  getOrder: (orderId: string) => apiRequest<Order>(`/api/orders/${encodeURIComponent(orderId)}`),

  cancelOrder: (orderId: string, reason?: string) =>
    apiRequest<Order>(`/api/orders/${encodeURIComponent(orderId)}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  advanceOrder: (orderId: string) =>
    apiRequest<Order>(`/api/orders/${encodeURIComponent(orderId)}/advance`, {
      method: 'POST',
      body: JSON.stringify({}),
    }),
}

export async function streamGenieChat(
  payload: {
    message: string
    history: { role: 'user' | 'assistant'; content: string }[]
    confirmation_id?: string
    high_value_confirmed?: boolean
  },
  onEvent: (event: string, data: any) => void,
  signal?: AbortSignal
): Promise<void> {
  const token = getStoredToken()
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
    signal,
  })

  if (!res.ok || !res.body) {
    throw new Error(`Chat stream failed (${res.status})`)
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    const chunks = buffer.split('\n\n')
    buffer = chunks.pop() || ''

    for (const chunk of chunks) {
      let eventName = 'message'
      let dataStr = ''
      for (const line of chunk.split('\n')) {
        if (line.startsWith('event:')) eventName = line.slice(6).trim()
        else if (line.startsWith('data:')) dataStr += line.slice(5).trim()
      }
      if (!dataStr) continue
      try {
        onEvent(eventName, JSON.parse(dataStr))
      } catch {
        onEvent(eventName, { raw: dataStr })
      }
    }
  }
}

export { API_BASE }
