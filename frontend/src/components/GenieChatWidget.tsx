import React, { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import {
  AlertTriangle,
  CheckCircle2,
  Maximize2,
  Send,
  Sparkles,
  Wrench,
  X,
} from 'lucide-react'
import { streamGenieChat } from '../api'
import { useAuth } from '../context/AuthContext'
import { useCart } from '../context/CartContext'
import type { ChatTurn, Dish, ToolTraceEntry } from '../types'

const renderInline = (text: string) => {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={idx} className="font-semibold">{part.slice(2, -2)}</strong>
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={idx} className="rounded bg-sand px-1 py-0.5 font-mono text-[11px]">{part.slice(1, -1)}</code>
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>
  })
}

export const GenieChatWidget: React.FC = () => {
  const { user } = useAuth()
  const { setCartDirect, setPreviewDirect, addItem, refreshCart, setDrawerOpen } = useCart()
  const location = useLocation()
  const [open, setOpen] = useState(false)
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [turns, setTurns] = useState<ChatTurn[]>([
    {
      id: 'w',
      role: 'assistant',
      content: 'Hi! Ask me for dish suggestions, spicy/mild swaps, or tell me your budget & time limit.',
    },
  ])
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (open) endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [turns, open, streaming])

  // Hide floating widget on full-page /genie, landing, and /auth screens.
  if (!user || location.pathname === '/genie' || location.pathname === '/' || location.pathname === '/auth') {
    return null
  }

  const sendMessage = async (text: string) => {
    const trimmed = text.trim()
    if (!trimmed || streaming) return

    const userId = `wu_${Date.now()}`
    const botId = `wa_${Date.now() + 1}`
    const history = turns
      .filter((t) => t.id !== 'w' && t.content)
      .slice(-10)
      .map((t) => ({ role: t.role, content: t.content }))

    setTurns((prev) => [
      ...prev,
      { id: userId, role: 'user', content: trimmed },
      { id: botId, role: 'assistant', content: '', toolTrace: [] },
    ])
    setInput('')
    setStreaming(true)

    const traceMap = new Map<string, ToolTraceEntry>()
    let traceCounter = 0

    try {
      await streamGenieChat({ message: trimmed, history }, (event, data) => {
        setTurns((prev) =>
          prev.map((turn) => {
            if (turn.id !== botId) return turn

            if (event === 'tool_call') {
              traceCounter += 1
              traceMap.set(data.name + traceCounter, {
                id: `${botId}_${traceCounter}`,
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
              return { ...turn, dishes: data.dishes ?? turn.dishes, restaurants: data.restaurants ?? turn.restaurants }
            }
            if (event === 'cart' && data.cart) {
              setCartDirect(data.cart)
              return turn
            }
            if (event === 'preview' && data.preview) {
              setPreviewDirect(data.preview)
              return { ...turn, preview: data.preview }
            }
            if (event === 'order' && data.order) {
              return { ...turn, order: data.order }
            }
            if (event === 'token') {
              return { ...turn, content: turn.content + (data.text || '') }
            }
            if (event === 'error') {
              return { ...turn, error: data.message || 'Unknown error' }
            }
            return turn
          })
        )
      })
    } catch (err) {
      setTurns((prev) =>
        prev.map((t) =>
          t.id === botId ? { ...t, error: err instanceof Error ? err.message : 'Chat stream failed' } : t
        )
      )
    } finally {
      setStreaming(false)
      void refreshCart()
    }
  }

  return (
    <div className="fixed bottom-5 right-5 z-40 flex flex-col items-end gap-3">
      {open && (
        <div className="flex h-[min(560px,calc(100vh-7rem))] w-[min(390px,calc(100vw-2rem))] flex-col overflow-hidden rounded-3xl border border-ink/15 bg-white shadow-2xl">
          {/* Header */}
          <div className="flex items-center justify-between bg-ink px-4 py-3 text-cream">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-accent text-white">
                <Sparkles className="h-4 w-4" />
              </div>
              <div className="leading-tight">
                <div className="font-display text-sm font-bold">Genie Assistant</div>
                <div className="text-[10px] text-cream/70">
                  {user.city} · {user.diet}
                </div>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <Link
                to="/genie"
                onClick={() => setOpen(false)}
                className="rounded-full p-1.5 text-cream/80 hover:bg-white/10 hover:text-cream transition-colors"
                title="Open full-page chat"
              >
                <Maximize2 className="h-4 w-4" />
              </Link>
              <button
                onClick={() => setOpen(false)}
                className="rounded-full p-1.5 text-cream/80 hover:bg-white/10 hover:text-cream transition-colors"
                aria-label="Close Genie chat"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto bg-cream/60 p-3.5 space-y-3 text-xs">
            {turns.map((turn) => (
              <div
                key={turn.id}
                className={`flex flex-col gap-1.5 ${turn.role === 'user' ? 'items-end' : 'items-start'}`}
              >
                {turn.toolTrace && turn.toolTrace.length > 0 && (
                  <div className="w-full rounded-xl border border-ink/10 bg-white px-2.5 py-1.5 font-mono text-[10px] text-muted">
                    <div className="mb-1 flex items-center gap-1 font-sans text-[10px] font-semibold text-ink/70">
                      <Wrench className="h-3 w-3 text-accent" /> MCP tools ({turn.toolTrace.length})
                    </div>
                    {turn.toolTrace.map((tr) => (
                      <div key={tr.id} className={tr.ok === false ? 'text-red-600' : 'text-leaf'}>
                        {tr.ok === undefined ? '⋯' : tr.ok ? '✓' : '✗'} {tr.name}
                        {tr.summary ? ` — ${tr.summary}` : ''}
                      </div>
                    ))}
                  </div>
                )}

                {(turn.content || (turn.role === 'assistant' && streaming && !turn.error)) && (
                  <div
                    className={`max-w-[90%] rounded-2xl px-3.5 py-2.5 leading-relaxed whitespace-pre-wrap ${
                      turn.role === 'user'
                        ? 'rounded-tr-sm bg-ink text-cream'
                        : 'rounded-tl-sm border border-ink/10 bg-white text-ink shadow-sm'
                    }`}
                  >
                    {turn.content ? (
                      turn.role === 'assistant' ? renderInline(turn.content) : turn.content
                    ) : (
                      <span className="inline-flex items-center gap-1 py-0.5">
                        <span className="typing-dot h-1.5 w-1.5 rounded-full bg-accent" />
                        <span className="typing-dot h-1.5 w-1.5 rounded-full bg-accent" />
                        <span className="typing-dot h-1.5 w-1.5 rounded-full bg-accent" />
                      </span>
                    )}
                  </div>
                )}

                {turn.error && (
                  <div className="flex w-full items-start gap-2 rounded-xl border border-amber-300 bg-amberwarm-soft px-3 py-2 text-[11px] text-amberwarm">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>{renderInline(turn.error)}</span>
                  </div>
                )}

                {turn.dishes && turn.dishes.length > 0 && (
                  <div className="w-full space-y-1.5">
                    {turn.dishes.slice(0, 3).map((d: Dish) => (
                      <div
                        key={d.id}
                        className="flex items-center justify-between gap-2 rounded-xl border border-ink/10 bg-white px-2.5 py-2"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-semibold text-ink">{d.name}</div>
                          <div className="text-[10px] text-muted">₹{d.price} · Spice {d.spice_level}/5</div>
                        </div>
                        <button
                          onClick={() => void addItem(d.id, 1)}
                          disabled={d.safe_for_user === false}
                          className="shrink-0 rounded-full bg-accent-soft px-2.5 py-1 text-[10px] font-bold text-accent hover:bg-accent hover:text-white disabled:opacity-40 transition-colors"
                        >
                          + Add
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                {turn.preview && (
                  <button
                    type="button"
                    onClick={() => {
                      setPreviewDirect(turn.preview!)
                      setDrawerOpen(true)
                    }}
                    className="rounded-full bg-accent px-3 py-1.5 text-[11px] font-semibold text-white shadow-sm hover:bg-accent-hover"
                  >
                    Open Preview &amp; Confirm (₹{turn.preview.total_amount})
                  </button>
                )}

                {turn.order && (
                  <Link
                    to={`/orders/${turn.order.order_id}`}
                    className="inline-flex items-center gap-1 rounded-full bg-leaf-soft px-3 py-1 text-[11px] font-semibold text-leaf"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Track {turn.order.order_id}
                  </Link>
                )}
              </div>
            ))}
            <div ref={endRef} />
          </div>

          {/* Input */}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              void sendMessage(input)
            }}
            className="flex items-center gap-2 border-t border-ink/10 bg-white p-2.5"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={streaming}
              placeholder="Ask Genie anything…"
              className="flex-1 rounded-full border border-ink/15 bg-cream/60 px-3.5 py-2 text-xs focus:border-accent focus:bg-white focus:outline-none"
            />
            <button
              type="submit"
              disabled={streaming || !input.trim()}
              className="flex h-8 w-8 items-center justify-center rounded-full bg-accent text-white hover:bg-accent-hover disabled:opacity-50 transition-colors"
              aria-label="Send message"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      )}

      {/* Floating Toggle Button */}
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-2 rounded-full bg-accent px-4 py-3 text-sm font-semibold text-white shadow-lift hover:bg-accent-hover transition-transform hover:scale-105"
        aria-label={open ? 'Close Genie Chat' : 'Open Genie Chat'}
      >
        {open ? <X className="h-5 w-5" /> : <Sparkles className="h-5 w-5" />}
        <span className="hidden sm:inline">{open ? 'Close' : 'Ask Genie'}</span>
      </button>
    </div>
  )
}
