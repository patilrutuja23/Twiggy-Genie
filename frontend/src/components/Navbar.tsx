import React from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { LogOut, MapPin, ShieldCheck, ShoppingBag, Sparkles, User as UserIcon } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useCart } from '../context/CartContext'

export const Navbar: React.FC = () => {
  const { user, logout } = useAuth()
  const { cart, setDrawerOpen } = useCart()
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
        <Link to={user ? '/browse' : '/'} className="flex items-center gap-2.5 group">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent text-white shadow-lift transition-transform group-hover:scale-105">
            <Sparkles className="h-5 w-5" />
          </div>
          <div className="leading-none">
            <div className="font-display text-lg font-bold tracking-tight text-ink">
              Twiggy <span className="text-accent">Genie</span>
            </div>
            <div className="text-[10px] font-medium uppercase tracking-widest text-muted">
              AI Food Ordering
            </div>
          </div>
        </Link>

        {user && (
          <nav className="hidden items-center gap-1 md:flex">
            <NavLink to="/browse" className={navCls}>
              Browse
            </NavLink>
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
        )}

        <div className="flex items-center gap-2.5">
          {user ? (
            <>
              <div className="hidden items-center gap-2 rounded-full border border-ink/10 bg-white px-3 py-1 text-xs font-medium text-ink/80 lg:flex">
                <MapPin className="h-3.5 w-3.5 text-accent" />
                <span>{user.city}</span>
                <span className="text-ink/20">|</span>
                <ShieldCheck className="h-3.5 w-3.5 text-leaf" />
                <span className="capitalize">{user.diet}</span>
              </div>
              <button
                onClick={() => setDrawerOpen(true)}
                className="relative inline-flex items-center gap-1.5 rounded-full border border-ink/15 bg-white px-3 py-1.5 text-xs font-semibold text-ink hover:border-accent/40 hover:bg-accent-soft transition-colors"
                aria-label="Open cart"
              >
                <ShoppingBag className="h-3.5 w-3.5 text-accent" />
                <span className="hidden sm:inline">Cart</span>
                {cart && cart.item_count > 0 && (
                  <span className="rounded-full bg-accent px-1.5 py-0.5 text-[10px] font-bold leading-none text-white">
                    {cart.item_count}
                  </span>
                )}
              </button>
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
                Create Account
              </Link>
            </>
          )}
        </div>
      </div>

      {user && (
        <div className="flex items-center justify-center gap-1.5 border-t border-ink/5 px-4 py-2 md:hidden">
          <NavLink to="/browse" className={navCls}>Browse</NavLink>
          <NavLink to="/genie" className={navCls}>Genie</NavLink>
          <NavLink to="/orders" className={navCls}>Orders</NavLink>
          <NavLink to="/profile" className={navCls}>Profile</NavLink>
        </div>
      )}
    </header>
  )
}
