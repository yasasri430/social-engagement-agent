import { useState } from 'react'

export function Card({ title, subtitle, right, children, className = '' }) {
  return (
    <section className={`bg-white rounded-2xl border border-line shadow-[0_1px_2px_rgba(42,30,23,.04)] ${className}`}>
      {(title || right) && (
        <header className="flex items-start justify-between gap-3 px-5 pt-4">
          <div>
            {title && <h3 className="font-semibold text-[15px]">{title}</h3>}
            {subtitle && <p className="text-xs text-ink-2 mt-0.5">{subtitle}</p>}
          </div>
          {right}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  )
}

export function Spinner({ label = 'Thinking' }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm text-ink-2">
      {label}
      <span className="dot-pulse inline-flex gap-0.5">
        <span className="w-1.5 h-1.5 rounded-full bg-current" />
        <span className="w-1.5 h-1.5 rounded-full bg-current" />
        <span className="w-1.5 h-1.5 rounded-full bg-current" />
      </span>
    </span>
  )
}

export function ErrorNote({ errors }) {
  const list = (Array.isArray(errors) ? errors : [errors]).filter(Boolean)
  if (!list.length) return null
  return (
    <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
      <strong className="font-semibold">Heads up: </strong>
      {list.map((e, i) => <div key={i} className="break-words">{e}</div>)}
    </div>
  )
}

/** Memory ON/OFF switch. Violet = memory. */
export function MemoryToggle({ value, onChange, size = 'md' }) {
  const pad = size === 'sm' ? 'px-2.5 py-1 text-xs' : 'px-3.5 py-1.5 text-sm'
  return (
    <div className="inline-flex rounded-full border border-line bg-white p-0.5" role="group" aria-label="Memory">
      {[false, true].map((on) => (
        <button
          key={String(on)}
          onClick={() => onChange(on)}
          aria-pressed={value === on}
          className={`${pad} rounded-full font-medium transition ${
            value === on ? (on ? 'bg-mem text-white' : 'bg-ink text-white') : 'text-ink-2 hover:text-ink'
          }`}
        >
          {on ? '◆ Memory ON' : 'Memory OFF'}
        </button>
      ))}
    </div>
  )
}

const KIND_LABEL = {
  post: 'Post',
  comment: 'Thread',
  edit: 'Voice lesson',
  reply: 'Reply',
  observation: 'Observation',
  experience: 'Experience',
  world: 'Fact',
  fact: 'Fact',
}

/** A single recalled memory. Click to expand the full text. */
export function MemoryChip({ m }) {
  const [open, setOpen] = useState(false)
  const user = m.tags?.find((t) => t.startsWith('user:'))?.slice(5)
  return (
    <button
      onClick={() => setOpen(!open)}
      title={open ? 'Collapse' : 'Expand memory'}
      className={`text-left w-full rounded-xl border px-3 py-2 transition ${
        m.cited ? 'border-mem bg-mem-soft ring-1 ring-mem/20' : 'border-mem-line bg-white hover:bg-mem-soft/60'
      }`}
    >
      <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-mem">
        <span>◆ {KIND_LABEL[m.kind] || m.kind}</span>
        {user && <span className="normal-case tracking-normal font-medium">@{user}</span>}
        {m.cited && <span className="ml-auto rounded-full bg-mem px-1.5 py-px text-[10px] text-white normal-case tracking-normal">used</span>}
        {m.source === 'local' && !m.cited && <span className="ml-auto text-[10px] text-ink-2 normal-case">local</span>}
      </div>
      <p className={`mt-1 text-[13px] leading-snug text-ink ${open ? '' : 'line-clamp-2'}`}>{m.text}</p>
    </button>
  )
}

export function MemoryList({ memories, title = 'Memories used', empty = 'No memories recalled.', groups }) {
  if (!memories) return null
  const byId = Object.fromEntries(memories.map((m) => [m.id, m]))
  const sections = groups
    ? Object.entries(groups)
        .map(([k, ids]) => [k, ids.map((id) => byId[id]).filter(Boolean)])
        .filter(([, ms]) => ms.length)
    : [[null, memories]]
  // memories that ended up in no group (deduped) still show
  const grouped = new Set(sections.flatMap(([, ms]) => ms.map((m) => m.id)))
  const rest = groups ? memories.filter((m) => !grouped.has(m.id)) : []
  const LABEL = { commenter: 'About this person', similar: 'Similar past threads', voice: "Ananya's voice lessons" }
  const cited = memories.filter((m) => m.cited).length
  return (
    <div>
      <div className="flex items-baseline justify-between mb-2">
        <h4 className="text-xs font-semibold uppercase tracking-wider text-mem">◆ {title}</h4>
        <span className="text-xs text-ink-2">
          {memories.length} recalled{cited ? ` · ${cited} cited` : ''}
        </span>
      </div>
      {!memories.length && <p className="text-sm text-ink-2">{empty}</p>}
      <div className="space-y-3">
        {[...sections, ...(rest.length ? [['other', rest]] : [])].map(([k, ms]) => (
          <div key={k || 'all'}>
            {k && <div className="text-[11px] font-medium text-ink-2 mb-1.5">{LABEL[k] || 'Other'}</div>}
            <div className="grid gap-1.5">
              {ms.map((m) => <MemoryChip key={m.id + m.text.slice(0, 20)} m={m} />)}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export function Pill({ children, tone = 'neutral' }) {
  const tones = {
    neutral: 'bg-cream text-ink border-line',
    mem: 'bg-mem-soft text-mem border-mem-line',
    coffee: 'bg-coffee-soft text-coffee border-[#ead3bf]',
    bad: 'bg-red-50 text-red-800 border-red-200',
    good: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  }
  return <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>
}

export function Avatar({ handle }) {
  const palette = ['#7a3e16', '#5b3fd4', '#257de0', '#008a17', '#b4531b', '#6b5b4e']
  const h = [...handle].reduce((a, c) => a + c.charCodeAt(0), 0)
  return (
    <span
      className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-sm font-semibold text-white"
      style={{ background: palette[h % palette.length] }}
    >
      {handle.replace(/[^a-z]/gi, '').slice(0, 2).toUpperCase()}
    </span>
  )
}

export function timeAgo(iso) {
  const d = new Date(iso)
  return d.toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
}
