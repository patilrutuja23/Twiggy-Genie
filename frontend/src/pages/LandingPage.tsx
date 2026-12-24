import React from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  Bot,
  Clock,
  Lock,
  ShieldCheck,
  Sparkles,
  Terminal,
  Utensils,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'

export const LandingPage: React.FC = () => {
  const { user } = useAuth()

  const features = [
    {
      icon: Bot,
      title: 'Natural-Language Ordering',
      desc: 'Ask for "spicy veg under ₹300 in 30 mins, no peanuts" or "swap paneer for something milder" across 120 restaurants and 3,000 dishes.',
    },
    {
      icon: ShieldCheck,
      title: 'Hard Backend Guardrails',
      desc: 'Veg, Jain, Eggetarian, Non-Veg, allergen aliases, unknown-allergen fail-closed checks, and closed-restaurant blocks enforced in server code.',
    },
    {
      icon: Lock,
      title: 'Cryptographic Confirmations',
      desc: 'Every order requires a single-use, expiring, snapshot-locked confirmation ID from preview_order—plus double approval above ₹2,000.',
    },
    {
      icon: Terminal,
      title: 'Standard MCP Server (/mcp)',
      desc: 'Official MCP Python SDK over Streamable HTTP exposing all 8 authenticated tools. Genie and external MCP clients share the exact same backend.',
    },
    {
      icon: Clock,
      title: 'Distance-Based Delivery ETA',
      desc: 'Real Haversine travel estimates from restaurant coordinates plus prep time—with transparent deterministic fallbacks when needed.',
    },
    {
      icon: Utensils,
      title: 'Prompt-Injection Hardened',
      desc: 'Untrusted restaurant descriptions are isolated as structured data and cannot alter delivery addresses, prices, or approval gates.',
    },
  ]

  const mcpTools = [
    'search_restaurants',
    'get_menu',
    'add_to_cart',
    'view_cart',
    'preview_order',
    'place_order',
    'track_order',
    'cancel_order',
  ]

  return (
    <div className="min-h-screen bg-cream">
      {/* Hero */}
      <section className="relative overflow-hidden border-b border-ink/5">
        <div className="pointer-events-none absolute -right-32 -top-32 h-96 w-96 rounded-full bg-accent/10 blur-3xl" />
        <div className="pointer-events-none absolute -left-24 bottom-0 h-80 w-80 rounded-full bg-leaf/10 blur-3xl" />

        <div className="mx-auto grid max-w-7xl gap-12 px-4 py-16 sm:px-6 lg:grid-cols-12 lg:items-center lg:py-24">
          <div className="lg:col-span-7">
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-accent/20 bg-accent-soft px-3.5 py-1 text-xs font-semibold text-accent">
              <Sparkles className="h-3.5 w-3.5" />
              India AI Open · Built on Official MCP Streamable HTTP
            </div>
            <h1 className="font-display text-4xl font-bold leading-[1.08] text-ink sm:text-5xl lg:text-6xl">
              Order smarter, safer, and faster with <span className="text-accent">Genie.</span>
            </h1>
            <p className="mt-5 max-w-xl text-base leading-relaxed text-muted sm:text-lg">
              Twiggy Genie pairs Gemini tool calling with a production-grade, JWT-authenticated MCP
              server. Every dietary rule, allergen check, price calculation, and order confirmation
              is verified deterministically on the backend.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link
                to={user ? '/genie' : '/auth?mode=signup'}
                className="inline-flex items-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-white shadow-lift hover:bg-accent-hover transition-colors"
              >
                {user ? 'Open Genie Chat' : 'Start Ordering Free'}
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/auth"
                className="inline-flex items-center gap-2 rounded-full border border-ink/15 bg-white px-6 py-3 text-sm font-semibold text-ink hover:bg-sand transition-colors"
              >
                Quick Evaluator Session
              </Link>
            </div>

            <div className="mt-10 grid max-w-lg grid-cols-3 gap-6 border-t border-ink/10 pt-6">
              <div>
                <div className="font-display text-2xl font-bold text-ink">120</div>
                <div className="text-xs font-medium text-muted">Restaurants · 6 cities</div>
              </div>
              <div>
                <div className="font-display text-2xl font-bold text-ink">3,000</div>
                <div className="text-xs font-medium text-muted">Verified Menu Dishes</div>
              </div>
              <div>
                <div className="font-display text-2xl font-bold text-ink">8</div>
                <div className="text-xs font-medium text-muted">Authenticated MCP Tools</div>
              </div>
            </div>
          </div>

          {/* Interactive preview card */}
          <div className="lg:col-span-5">
            <div className="rounded-3xl border border-ink/10 bg-white p-5 shadow-card">
              <div className="mb-4 flex items-center justify-between border-b border-ink/5 pb-3">
                <div className="flex items-center gap-2">
                  <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-accent-soft text-accent">
                    <Sparkles className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-ink">Genie Live Preview</div>
                    <div className="text-[11px] text-muted">Veg · No peanuts · Bengaluru</div>
                  </div>
                </div>
                <span className="rounded-full bg-leaf-soft px-2.5 py-0.5 text-[11px] font-semibold text-leaf">
                  MCP Connected
                </span>
              </div>

              <div className="space-y-3 text-sm">
                <div className="ml-auto max-w-[85%] rounded-2xl rounded-tr-sm bg-ink px-4 py-2.5 text-cream">
                  Order something spicy under ₹400, no peanuts, delivered fast.
                </div>

                <div className="rounded-xl border border-ink/10 bg-cream px-3 py-2 font-mono text-[11px] text-muted">
                  <div className="flex items-center justify-between text-leaf">
                    <span>✓ search_restaurants(city="Bengaluru", min_spice=3)</span>
                    <span>14ms</span>
                  </div>
                  <div className="mt-1 flex items-center justify-between text-leaf">
                    <span>✓ add_to_cart(dish_id="D0001", qty=1)</span>
                    <span>9ms</span>
                  </div>
                </div>

                <div className="rounded-2xl border border-ink/10 bg-white p-3.5 shadow-sm">
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="font-semibold text-ink">Mysore Masala Dosa</div>
                      <div className="text-xs text-muted">Chaat Hub 1 · R001 · Spice 4/5</div>
                    </div>
                    <div className="font-display font-bold text-ink">₹343</div>
                  </div>
                  <div className="mt-2.5 flex items-center justify-between border-t border-ink/5 pt-2.5 text-xs">
                    <span className="inline-flex items-center gap-1 font-medium text-leaf">
                      <ShieldCheck className="h-3.5 w-3.5" /> Veg &amp; Peanut-Free Verified
                    </span>
                    <span className="font-medium text-muted">~24 min ETA</span>
                  </div>
                </div>

                <div className="flex items-center justify-between rounded-xl bg-accent-soft px-3.5 py-2.5 text-xs font-semibold text-accent">
                  <span>Awaiting explicit preview confirmation</span>
                  <Lock className="h-3.5 w-3.5" />
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="mx-auto max-w-7xl px-4 py-20 sm:px-6">
        <div className="max-w-2xl">
          <div className="text-xs font-bold uppercase tracking-widest text-accent">Architecture</div>
          <h2 className="mt-2 font-display text-3xl font-bold text-ink sm:text-4xl">
            Engineered like a real food-tech commerce platform.
          </h2>
          <p className="mt-3 text-muted">
            Zero mocked checkout flows. Every chat action runs through the same authenticated MCP
            tool layer exposed to MCP Inspector and external agents.
          </p>
        </div>

        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {features.map((f) => (
            <div
              key={f.title}
              className="rounded-2xl border border-ink/10 bg-white p-6 shadow-card transition-transform hover:-translate-y-0.5"
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-soft text-accent">
                <f.icon className="h-5 w-5" />
              </div>
              <h3 className="mt-4 font-display text-lg font-semibold text-ink">{f.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted">{f.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* MCP Tools Strip */}
      <section id="mcp" className="border-y border-ink/10 bg-ink text-cream">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
          <div className="grid gap-8 lg:grid-cols-12 lg:items-center">
            <div className="lg:col-span-5">
              <div className="text-xs font-bold uppercase tracking-widest text-accent">
                Streamable HTTP · /mcp
              </div>
              <h2 className="mt-2 font-display text-3xl font-bold">
                One authenticated MCP contract for Genie and evaluators.
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-cream/70">
                Fetch a scoped JWT from <code className="rounded bg-white/10 px-1.5 py-0.5">POST /api/eval/token</code> and connect MCP Inspector or any compliant client directly to <code className="rounded bg-white/10 px-1.5 py-0.5">/mcp</code> with Bearer auth.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:col-span-7">
              {mcpTools.map((t, idx) => (
                <div
                  key={t}
                  className="rounded-xl border border-white/10 bg-white/5 px-3.5 py-3 font-mono text-xs"
                >
                  <div className="text-[10px] text-accent">0{idx + 1}</div>
                  <div className="mt-1 font-medium text-cream break-all">{t}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Safety Footer Callout */}
      <section id="safety" className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
        <div className="flex flex-col items-start justify-between gap-6 rounded-3xl border border-leaf/20 bg-leaf-soft p-8 sm:flex-row sm:items-center">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-leaf">
              <ShieldCheck className="h-4 w-4" /> Defense-in-Depth Safety
            </div>
            <h3 className="mt-1 font-display text-2xl font-bold text-ink">
              Ready to test with your own dietary profile &amp; allergies?
            </h3>
            <p className="mt-1 text-sm text-ink/70">
              Try Veg, Jain, Eggetarian, or Non-Veg with allergen alias protection and ₹2,000+ double confirmation.
            </p>
          </div>
          <Link
            to={user ? '/genie' : '/auth?mode=signup'}
            className="shrink-0 rounded-full bg-ink px-6 py-3 text-sm font-semibold text-cream hover:bg-ink/90 transition-colors"
          >
            Launch Twiggy Genie
          </Link>
        </div>
      </section>
    </div>
  )
}
