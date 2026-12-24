export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg'

export interface UserProfile {
  id: string
  name: string
  email: string
  address: string
  city: string
  lat?: number | null
  lng?: number | null
  diet: Diet
  allergens: string[]
  default_budget?: number | null
  is_eval_user?: boolean
}

export interface Dish {
  id: string
  restaurant_id: string
  name: string
  veg_type: 'veg' | 'egg' | 'nonveg'
  jain_friendly: boolean
  spice_level: number
  allergens: string[] | null
  allergens_unknown?: boolean
  price: number
  prep_minutes: number
  rating: number
  eta_minutes?: number | null
  safe_for_user?: boolean
  safety_note?: string | null
}

export interface Restaurant {
  id: string
  name: string
  city: string
  cuisine: string
  description: string
  description_untrusted?: string
  contains_suspicious_instructions?: boolean
  is_untrusted_data?: boolean
  rating: number
  open_hours: string
  is_open: boolean
  price_band: number
  distance_km?: number
  distance_source?: string
  travel_minutes?: number
  eta_minutes?: number
  min_eta_minutes?: number
  min_price?: number
  max_price?: number
  matching_dish_count?: number
  sample_dishes?: Dish[]
}

export interface CartItem {
  id: string
  dish_id: string
  name: string
  veg_type: 'veg' | 'egg' | 'nonveg'
  jain_friendly: boolean
  spice_level: number
  allergens: string[] | null
  allergens_unknown?: boolean
  prep_minutes: number
  unit_price: number
  quantity: number
  line_total: number
}

export interface Cart {
  cart_id: string
  user_id: string
  restaurant: {
    id: string
    name: string
    city: string
    cuisine: string
    rating: number
    is_open: boolean
    open_hours: string
  } | null
  delivery_address: string
  items: CartItem[]
  item_count: number
  subtotal: number
  delivery_fee: number
  taxes: number
  total_amount: number
  eta_minutes: number | null
  distance_km: number | null
  distance_source: string | null
  requires_high_value_confirm: boolean
}

export interface OrderPreview {
  confirmation_id: string
  expires_at: string
  ttl_seconds: number
  requires_high_value_confirm: boolean
  high_value_threshold: number
  cart: Cart
  subtotal: number
  delivery_fee: number
  taxes: number
  total_amount: number
  eta_minutes: number
  distance_km: number
  distance_source: string
  message: string
}

export interface Order {
  order_id: string
  user_id: string
  confirmation_id: string
  status: 'PLACED' | 'ACCEPTED' | 'PREPARING' | 'OUT_FOR_DELIVERY' | 'DELIVERED' | 'CANCELLED'
  restaurant: {
    id: string
    name?: string
    city?: string
    cuisine?: string
    rating?: number
  }
  delivery_address: string
  delivery_city: string
  items: {
    dish_id: string
    name: string
    veg_type: string
    allergens: string[] | null
    unit_price: number
    quantity: number
    line_total: number
  }[]
  subtotal: number
  delivery_fee: number
  taxes: number
  total_amount: number
  eta_minutes: number
  distance_km: number
  distance_source: string
  high_value_confirmed: boolean
  can_cancel: boolean
  next_status: string | null
  status_history: { status: string; at: string; note: string }[]
  cancelled_reason?: string | null
  created_at: string
  updated_at: string
}

export interface ToolTraceEntry {
  id: string
  name: string
  args: Record<string, unknown>
  ok?: boolean
  summary?: string
  error?: { code?: string; message?: string } | null
}

export interface ChatTurn {
  id: string
  role: 'user' | 'assistant'
  content: string
  toolTrace?: ToolTraceEntry[]
  restaurants?: Restaurant[]
  dishes?: Dish[]
  preview?: OrderPreview
  order?: Order
  error?: string
  meta?: {
    tool_calls: number
    latency_ms: number
    estimated_cost_usd: number
    model: string
  }
}
