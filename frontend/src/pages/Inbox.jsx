import { useEffect, useState } from 'react'
import { api } from '../api'
import { Avatar, Card, ErrorNote, MemoryList, MemoryToggle, Pill, Spinner, timeAgo } from '../components'

const SENTIMENT_TONE = { negative: 'bad', positive: 'good', neutral: 'neutral', mixed: 'neutral' }

export default function Inbox({ onMemoryChanged }) {
  const [comments, setComments] = useState(null)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(null)
  const [useMemory, setUseMemory] = useState(true)
  const [compare, setCompare] = useState(false)
  const [drafts, setDrafts] = useState({}) // key `${id}:${on}` -> result | 'loading' | {error}
  const [text, setText] = useState('')
  const [approving, setApproving] = useState(false)
  const [toast, setToast] = useState(null)

  const load = async () => {
    try {
      const list = await api.pending()
      setComments(list)
      setError(null)
      if (list.length && !list.find((c) => c.id === selected)) setSelected(list[0].id)
    } catch (e) {
      setError(e.message)
    }
  }
  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const comment = comments?.find((c) => c.id === selected)
  const key = (on) => `${selected}:${on}`

  const generate = async (on) => {
    if (!selected) return
    setDrafts((d) => ({ ...d, [key(on)]: 'loading' }))
    try {
      const r = await api.draft(selected, on)
      setDrafts((d) => ({ ...d, [`${r.comment_id}:${on}`]: r }))
      if (on === useMemory) setText(r.draft)
    } catch (e) {
      setDrafts((d) => ({ ...d, [key(on)]: { error: e.message } }))
    }
  }

  // Auto-draft when selecting a comment / switching modes.
  useEffect(() => {
    if (!selected) return
    const modes = compare ? [false, true] : [useMemory]
    modes.forEach((on) => { if (!drafts[key(on)]) generate(on) })
    const cur = drafts[key(useMemory)]
    setText(cur && cur !== 'loading' && !cur.error ? cur.draft : '')
  }, [selected, useMemory, compare]) // eslint-disable-line react-hooks/exhaustive-deps

  const current = drafts[key(useMemory)]
  const original = current && current !== 'loading' && !current.error ? current.draft : ''
  const edited = original && text.trim() !== original.trim()

  const approve = async () => {
    if (!text.trim()) return
    setApproving(true)
    try {
      const r = await api.approve(selected, text.trim(), original)
      setToast({ ...r, handle: comment.username })
      setDrafts((d) => Object.fromEntries(Object.entries(d).filter(([k]) => !k.startsWith(selected + ':'))))
      setSelected(null)
      await load()
      onMemoryChanged?.()
    } catch (e) {
      setToast({ ok: false, errors: [e.message] })
    } finally {
      setApproving(false)
    }
  }

  const resetInbox = async () => {
    await api.resetInbox()
    setDrafts({})
    load()
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
      {/* ------------------------------------------------ comment queue */}
      <div>
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="text-lg font-semibold">New comments</h2>
          <button onClick={resetInbox} className="text-xs text-ink-2 hover:text-coffee" title="Put all demo comments back">
            reset demo inbox
          </button>
        </div>
        {error && <ErrorNote errors={error} />}
        {!comments && !error && <Spinner label="Loading" />}
        {comments && !comments.length && (
          <Card><p className="text-sm text-ink-2">Inbox zero ☕ Every reply you approved is now in memory.</p></Card>
        )}
        <ul className="space-y-2">
          {comments?.map((c) => (
            <li key={c.id}>
              <button
                onClick={() => setSelected(c.id)}
                className={`w-full rounded-2xl border p-3 text-left transition ${
                  selected === c.id ? 'border-coffee bg-white shadow-sm' : 'border-line bg-white/60 hover:bg-white'
                }`}
              >
                <div className="flex gap-3">
                  <Avatar handle={c.username} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-sm font-semibold">@{c.username}</span>
                      <span className="ml-auto shrink-0 text-[11px] text-ink-2">{timeAgo(c.timestamp)}</span>
                    </div>
                    <p className="mt-0.5 line-clamp-2 text-sm text-ink">{c.text}</p>
                    <div className="mt-1.5 flex gap-1.5">
                      <Pill tone={SENTIMENT_TONE[c.sentiment]}>{c.sentiment}</Pill>
                      {c.post && <Pill>{c.post.topic}</Pill>}
                    </div>
                  </div>
                </div>
              </button>
            </li>
          ))}
        </ul>
      </div>

      {/* ------------------------------------------------ workspace */}
      <div className="space-y-4">
        {toast && <ApprovedToast t={toast} onClose={() => setToast(null)} />}
        {!comment && comments?.length > 0 && <Card><p className="text-sm text-ink-2">Pick a comment to draft a reply.</p></Card>}
        {comment && (
          <>
            <Card>
              <div className="flex gap-3">
                <Avatar handle={comment.username} />
                <div className="flex-1">
                  <div className="text-sm"><span className="font-semibold">@{comment.username}</span>{' '}
                    <span className="text-ink-2">commented on</span>{' '}
                    <span className="font-medium">{comment.post?.id} · {comment.post?.format} about {comment.post?.topic}</span>
                  </div>
                  {comment.post && <p className="mt-0.5 text-xs italic text-ink-2">“{comment.post.caption}”</p>}
                  <p className="mt-3 text-[17px] leading-relaxed">{comment.text}</p>
                </div>
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-line pt-4">
                <MemoryToggle value={useMemory} onChange={setUseMemory} />
                <button
                  onClick={() => setCompare(!compare)}
                  className={`rounded-full border px-3.5 py-1.5 text-sm font-medium ${compare ? 'border-mem bg-mem-soft text-mem' : 'border-line text-ink-2 hover:text-ink'}`}
                >
                  {compare ? '✓ Side-by-side' : 'Compare with / without memory'}
                </button>
                <button onClick={() => generate(useMemory)} className="ml-auto text-sm text-ink-2 hover:text-coffee">↻ Regenerate</button>
              </div>
            </Card>

            {compare ? (
              <div className="grid gap-4 md:grid-cols-2">
                <DraftResult r={drafts[key(false)]} on={false} />
                <DraftResult r={drafts[key(true)]} on={true} />
              </div>
            ) : (
              <DraftResult r={current} on={useMemory} />
            )}

            <Card title="Approve or edit" subtitle={edited ? 'Your edit will be retained as a brand-voice preference ◆' : 'Edit freely, the agent learns from your changes.'}>
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                rows={3}
                placeholder="Draft will appear here…"
                className="w-full resize-y rounded-xl border border-line bg-cream/50 p-3 text-[15px] outline-none focus:border-coffee"
              />
              <div className="mt-3 flex items-center gap-3">
                <button
                  onClick={approve}
                  disabled={!text.trim() || approving}
                  className="rounded-full bg-coffee px-5 py-2 text-sm font-semibold text-white hover:bg-ink disabled:opacity-50"
                >
                  {approving ? 'Saving to memory…' : edited ? 'Approve edited reply' : 'Approve & post'}
                </button>
                {edited && (
                  <button onClick={() => setText(original)} className="text-sm text-ink-2 hover:text-ink">Undo edits</button>
                )}
                <span className="ml-auto text-xs text-ink-2">{text.length} chars</span>
              </div>
            </Card>
          </>
        )}
      </div>
    </div>
  )
}

function DraftResult({ r, on }) {
  const head = (
    <div className="mb-3 flex items-center gap-2">
      <Pill tone={on ? 'mem' : 'neutral'}>{on ? '◆ With memory' : 'Without memory'}</Pill>
      {r && r !== 'loading' && r.latency_ms != null && <span className="text-xs text-ink-2">{(r.latency_ms / 1000).toFixed(1)}s</span>}
    </div>
  )
  return (
    <Card className={on ? 'border-mem-line' : ''}>
      {head}
      {(!r || r === 'loading') && <Spinner label={on ? 'Recalling memories & drafting' : 'Drafting'} />}
      {r?.error && <ErrorNote errors={r.error} />}
      {r && r !== 'loading' && !r.error && (
        <>
          <blockquote className={`rounded-xl px-4 py-3 text-[15px] leading-relaxed ${on ? 'bg-mem-soft/60' : 'bg-cream'}`}>
            {r.draft}
          </blockquote>
          {r.rationale && <p className="mt-2 text-xs text-ink-2"><span className="font-semibold">Why: </span>{r.rationale}</p>}
          <ErrorNote errors={r.errors} />
          {on && (
            <div className="mt-4">
              <MemoryList memories={r.memories} groups={r.memory_groups} empty="Nothing in memory yet. Load history first." />
            </div>
          )}
          {!on && <p className="mt-4 text-xs text-ink-2">No memory: the agent doesn't know this person, past threads, or Ananya's voice.</p>}
        </>
      )}
    </Card>
  )
}

function ApprovedToast({ t, onClose }) {
  return (
    <div className={`rounded-2xl border p-4 text-sm ${t.ok ? 'border-mem-line bg-mem-soft' : 'border-amber-200 bg-amber-50'}`}>
      <div className="flex items-start gap-3">
        <div className="flex-1">
          {t.ok ? (
            <>
              <div className="font-semibold text-mem">◆ Retained to memory: {t.retained.join(' + ')}</div>
              {t.lesson && <p className="mt-1 text-ink">New voice lesson learned: <em>“{t.lesson}”</em></p>}
              {!t.edited && <p className="mt-1 text-ink-2">Reply to @{t.handle} saved, so next time the agent will remember this thread.</p>}
            </>
          ) : (
            <ErrorNote errors={t.errors} />
          )}
        </div>
        <button onClick={onClose} className="text-ink-2 hover:text-ink" aria-label="Dismiss">✕</button>
      </div>
    </div>
  )
}
