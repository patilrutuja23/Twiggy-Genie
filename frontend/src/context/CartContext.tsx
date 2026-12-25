import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api } from '../api'
import type { Cart, Order, OrderPreview } from '../types'
import { useAuth } from './AuthContext'

interface CartContextValue {
  cart: Cart | null
  busy: boolean
  error: string | null
  preview: OrderPreview | null
  drawerOpen: boolean
  setDrawerOpen: (open: boolean) => void
  setCartDirect: (cart: Cart) => void
  setPreviewDirect: (preview: OrderPreview | null) => void
  clearError: () => void
  refreshCart: () => Promise<void>
  addItem: (dishId: string, quantity?: number, replaceCart?: boolean) => Promise<boolean>
  updateQty: (dishId: string, quantity: number) => Promise<void>
  clearCart: () => Promise<void>
  requestPreview: () => Promise<OrderPreview | null>
  placeOrder: (confirmationId: string, highValueConfirmed?: boolean) => Promise<Order | null>
}

const CartContext = createContext<CartContextValue | null>(null)

export const CartProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth()
  const [cart, setCart] = useState<Cart | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [preview, setPreview] = useState<OrderPreview | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)

  const refreshCart = useCallback(async () => {
    if (!user) {
      setCart(null)
      setPreview(null)
      return
    }
    try {
      const c = await api.getCart()
      setCart(c)
    } catch {
      // ignore initial error
    }
  }, [user])

  useEffect(() => {
    void refreshCart()
  }, [refreshCart])

  const addItem = useCallback(async (dishId: string, quantity = 1, replaceCart = false) => {
    setError(null)
    setBusy(true)
    try {
      const updated = await api.addToCart(dishId, quantity, replaceCart)
      setCart(updated)
      setPreview(null)
      return true
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add dish to cart')
      return false
    } finally {
      setBusy(false)
    }
  }, [])

  const updateQty = useCallback(async (dishId: string, quantity: number) => {
    setError(null)
    setBusy(true)
    try {
      const updated = await api.updateCartItem(dishId, quantity)
      setCart(updated)
      setPreview(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update quantity')
    } finally {
      setBusy(false)
    }
  }, [])

  const clearCart = useCallback(async () => {
    setError(null)
    setBusy(true)
    try {
      const updated = await api.clearCart()
      setCart(updated)
      setPreview(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not clear cart')
    } finally {
      setBusy(false)
    }
  }, [])

  const requestPreview = useCallback(async () => {
    setError(null)
    setBusy(true)
    try {
      const p = await api.previewOrder()
      setPreview(p)
      setCart(p.cart)
      return p
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not preview order')
      return null
    } finally {
      setBusy(false)
    }
  }, [])

  const placeOrder = useCallback(async (confirmationId: string, highValueConfirmed = false) => {
    setError(null)
    setBusy(true)
    try {
      const order = await api.placeOrder(confirmationId, highValueConfirmed)
      setPreview(null)
      const fresh = await api.getCart()
      setCart(fresh)
      return order
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not place order')
      return null
    } finally {
      setBusy(false)
    }
  }, [])

  return (
    <CartContext.Provider
      value={{
        cart,
        busy,
        error,
        preview,
        drawerOpen,
        setDrawerOpen,
        setCartDirect: setCart,
        setPreviewDirect: setPreview,
        clearError: () => setError(null),
        refreshCart,
        addItem,
        updateQty,
        clearCart,
        requestPreview,
        placeOrder,
      }}
    >
      {children}
    </CartContext.Provider>
  )
}

export function useCart() {
  const ctx = useContext(CartContext)
  if (!ctx) throw new Error('useCart must be used inside CartProvider')
  return ctx
}
