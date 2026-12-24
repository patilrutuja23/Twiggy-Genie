import React from 'react'
import { Flame, ShieldAlert, ShieldCheck, Sparkles } from 'lucide-react'

export const DietDot: React.FC<{ vegType: string; jainFriendly?: boolean }> = ({
  vegType,
  jainFriendly,
}) => {
  const color =
    vegType === 'veg'
      ? 'border-leaf text-leaf'
      : vegType === 'egg'
      ? 'border-amberwarm text-amberwarm'
      : 'border-red-600 text-red-600'
  const dot =
    vegType === 'veg'
      ? 'bg-leaf'
      : vegType === 'egg'
      ? 'bg-amberwarm'
      : 'bg-red-600'
  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        className={`inline-flex h-4 w-4 items-center justify-center rounded-[4px] border ${color}`}
        title={vegType}
      >
        <span className={`h-2 w-2 rounded-full ${dot}`} />
      </span>
      {jainFriendly && (
        <span className="inline-flex items-center gap-0.5 rounded-full bg-leaf-soft px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-leaf">
          <Sparkles className="h-2.5 w-2.5" /> Jain
        </span>
      )}
    </span>
  )
}

export const SpiceBadge: React.FC<{ level: number }> = ({ level }) => {
  const label =
    level === 0 ? 'Mild (0)' : level <= 2 ? `Gentle (${level})` : level === 3 ? `Medium (${level})` : `Spicy (${level})`
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-sand px-2 py-0.5 text-[11px] font-medium text-ink/80">
      <Flame className={`h-3 w-3 ${level >= 4 ? 'text-accent' : level >= 2 ? 'text-amber-600' : 'text-muted'}`} />
      {label}
    </span>
  )
}

export const SafetyPill: React.FC<{ safe?: boolean; note?: string | null }> = ({ safe, note }) => {
  if (safe === undefined) return null
  if (safe) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-leaf-soft px-2 py-0.5 text-[11px] font-semibold text-leaf">
        <ShieldCheck className="h-3 w-3" /> Safe
      </span>
    )
  }
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-[11px] font-semibold text-red-700"
      title={note || 'Blocked by dietary or allergen guardrail'}
    >
      <ShieldAlert className="h-3 w-3" /> Restricted
    </span>
  )
}
