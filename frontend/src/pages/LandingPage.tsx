import React from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { useAuth } from '../context/AuthContext'

export const LandingPage: React.FC = () => {
  const { user } = useAuth()

  return (
    <div className="relative flex min-h-[calc(100vh-4rem)] flex-col items-center justify-center overflow-hidden bg-cream px-4 py-16 sm:px-6">
      <div className="pointer-events-none absolute -right-32 -top-32 h-96 w-96 rounded-full bg-accent/10 blur-3xl" />
      <div className="pointer-events-none absolute -left-24 bottom-0 h-80 w-80 rounded-full bg-leaf/10 blur-3xl" />

      <div className="relative mx-auto max-w-2xl text-center">
        <h1 className="font-display text-4xl font-bold leading-[1.08] text-ink sm:text-5xl lg:text-6xl">
          Order smarter, safer, and faster with <span className="text-accent">Genie.</span>
        </h1>
        <p className="mx-auto mt-5 max-w-xl text-base leading-relaxed text-muted sm:text-lg">
          Your AI food ordering assistant with dietary and allergen safety, live cart tracking,
          and explicit confirmation on every order.
        </p>

        <div className="mt-9 flex flex-wrap items-center justify-center gap-3">
          <Link
            to={user ? '/browse' : '/auth'}
            className="inline-flex items-center gap-2 rounded-full bg-accent px-7 py-3.5 text-sm font-semibold text-white shadow-lift hover:bg-accent-hover transition-colors"
          >
            {user ? 'Browse Restaurants' : 'Sign in'}
            <ArrowRight className="h-4 w-4" />
          </Link>
          {!user && (
            <Link
              to="/auth?mode=signup"
              className="inline-flex items-center gap-2 rounded-full border border-ink/15 bg-white px-7 py-3.5 text-sm font-semibold text-ink hover:bg-sand transition-colors"
            >
              Create Account
            </Link>
          )}
        </div>
      </div>
    </div>
  )
}
