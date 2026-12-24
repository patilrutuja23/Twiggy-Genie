import React from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { LogOut, MapPin, ShieldCheck, Sparkles, User as UserIcon } from 'lucide-react'
import { useAuth } from '../context/AuthContext'

export const Navbar: React.FC = () => {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const handleLogout = () => {
    logout()
    navigate('/')
  }

  const navCls = ({ isActive }: { isActive: boolean }) =>
    `rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors ${
      isActive ? 'bg-ink text-cream' : 'text-ink/75 hover:bg-sand hover:text-ink'
    }`

  return (
    <header className="sticky top-0 z-40 border-b border-ink/10 bg-cream/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <Link to="/" className="flex items-center gap-2.5 group">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent text-white shadow-lift transition-transform group-hover:scale-105">
            <Sparkles className="h-5 w-5" />
          </div>
          <div className="leading-none">
            <div className="font-display text-lg font-bold tracking-tight text-ink">
              Twiggy <span className="text-accent">Genie</span>
            </div>
            <div className="text-[10px] font-medium uppercase tracking-widest text-muted">
              MCP Food Agent
            </div>
          </div>
        </Link>

        {user ? (
          <nav className="hidden items-center gap-1 md:flex">
            <NavLink to="/genie" className={navCls}>
              Genie Chat
            </NavLink>
            <NavLink to="/orders" className={navCls}>
              Orders
            </NavLink>
            <NavLink to="/profile" className={navCls}>
              Preferences
            </NavLink>
          </nav>
        ) : (
          <nav className="hidden items-center gap-4 text-sm font-medium text-muted md:flex">
            <a href="#features" className="hover:text-ink transition-colors">Features</a>
            <a href="#safety" className="hover:text-ink transition-colors">Safety</a>
            <a href="#mcp" className="hover:text-ink transition-colors">MCP Server</a>
          </nav>
        )}

        <div className="flex items-center gap-2.5">
          {user ? (
            <>
              <div className="hidden items-center gap-2 rounded-full border border-ink/10 bg-white px-3 py-1 text-xs font-medium text-ink/80 sm:flex">
                <MapPin className="h-3.5 w-3.5 text-accent" />
                <span>{user.city}</span>
                <span className="text-ink/20">|</span>
                <ShieldCheck className="h-3.5 w-3.5 text-leaf" />
                <span className="capitalize">{user.diet}</span>
              </div>
              <Link
                to="/profile"
                className="flex h-9 w-9 items-center justify-center rounded-full border border-ink/10 bg-white text-ink hover:bg-sand transition-colors md:hidden"
                aria-label="Profile"
              >
                <UserIcon className="h-4 w-4" />
              </Link>
              <button
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 rounded-full border border-ink/10 bg-white px-3 py-1.5 text-xs font-semibold text-ink/80 hover:border-ink/25 hover:text-ink transition-colors"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Sign out</span>
              </button>
            </>
          ) : (
            <>
              <Link
                to="/auth"
                className="rounded-full px-4 py-2 text-sm font-semibold text-ink hover:bg-sand transition-colors"
              >
                Sign in
              </Link>
              <Link
                to="/auth?mode=signup"
                className="rounded-full bg-accent px-4 py-2 text-sm font-semibold text-white shadow-lift hover:bg-accent-hover transition-colors"
              >
                Try Genie
              </Link>
            </>
          )}
        </div>
      </div>

      {user && (
        <div className="flex items-center justify-center gap-2 border-t border-ink/5 px-4 py-2 md:hidden">
          <NavLink to="/genie" className={navCls}>Genie</NavLink>
          <NavLink to="/orders" className={navCls}>Orders</NavLink>
          <NavLink to="/profile" className={navCls}>Profile</NavLink>
        </div>
      )}
    </header>
  )
}
