import { useState } from 'react'
import { api } from '../api'
import { Card, ErrorNote, MemoryList, MemoryToggle, Pill, Spinner } from '../components'

const SUGGESTIONS = [
  'What should we post this weekend?',
  'We have a new Monsoon Malabar batch. How should we announce it?',
  'Should we run a 20% off offer post on Monday morning?',
  'What content gets the most saves?',
]

export default function Planner() {
  const [question, setQuestion] = useState(SUGGESTIONS[0])
  const [mode, setMode] = useState('compare') // compare | single
  const [useMemory, setUseMemory] = useState(true)
  const [results, setResults] = useState({})
  const [error, setError] = useState(null)

  const ask = async (q = question) => {
    if (!q.trim()) return
    setError(null)
    const modes = mode === 'compare' ? [false, true] : [useMemory]
    setResults(Object.fromEntries(modes.map((m) => [m, 'loading'])))
    await Promise.all(
      modes.map(async (m) => {
        try {
          const r = await api.plan(q, m)
          setResults((s) => ({ ...s, [m]: r }))
        } catch (e) {
          setResults((s) => ({ ...s, [m]: { error: e.message } }))
        }
      }),
    )
  }

  return (
    <div className="space-y-5">
      <Card>
        <h2 className="text-lg font-semibold">Post planner</h2>
        <p className="text-sm text-ink-2">Ask about your next post. With memory on, Hindsight <em>reflects</em> over every past post’s performance.</p>
        <form
          onSubmit={(e) => { e.preventDefault(); ask() }}
          className="mt-4 flex flex-wrap gap-2"
        >
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            className="min-w-[280px] flex-1 rounded-full border border-line bg-cream/50 px-4 py-2.5 text-[15px] outline-none focus:border-coffee"
            placeholder="What should we post this weekend?"
          />
          <button className="rounded-full bg-coffee px-6 py-2.5 text-sm font-semibold text-white hover:bg-ink">Ask the agent</button>
        </form>
        <div className="mt-3 flex flex-wrap gap-2">
          {SUGGESTIONS.map((s) => (
            <button key={s} onClick={() => { setQuestion(s); ask(s) }} className="rounded-full border border-line px-3 py-1 text-xs text-ink-2 hover:border-coffee hover:text-coffee">
              {s}
            </button>
          ))}
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-line pt-4">
          <div className="inline-flex rounded-full border border-line bg-white p-0.5 text-sm">
            {[['compare', 'Side-by-side (OFF vs ON)'], ['single', 'Single answer']].map(([id, label]) => (
              <button key={id} onClick={() => setMode(id)} className={`rounded-full px-3.5 py-1.5 font-medium ${mode === id ? 'bg-ink text-white' : 'text-ink-2'}`}>
                {label}
              </button>
            ))}
          </div>
          {mode === 'single' && <MemoryToggle value={useMemory} onChange={setUseMemory} />}
        </div>
        <ErrorNote errors={error} />
      </Card>

      {Object.keys(results).length > 0 && (
        <div className={`grid gap-5 ${mode === 'compare' ? 'lg:grid-cols-2' : ''}`}>
          {[false, true].filter((m) => m in results).map((m) => <PlanResult key={String(m)} r={results[m]} on={m} />)}
        </div>
      )}
    </div>
  )
}

function PlanResult({ r, on }) {
  const [showReflection, setShowReflection] = useState(false)
  return (
    <Card className={on ? 'border-mem-line' : ''}>
      <div className="mb-4 flex items-center gap-2">
        <Pill tone={on ? 'mem' : 'neutral'}>{on ? '◆ Memory ON: Hindsight reflect' : 'Memory OFF: generic LLM'}</Pill>
        {r?.latency_ms != null && <span className="text-xs text-ink-2">{(r.latency_ms / 1000).toFixed(1)}s</span>}
      </div>
      {r === 'loading' && <Spinner label={on ? 'Reflecting over post history' : 'Thinking'} />}
      {r?.error && <ErrorNote errors={r.error} />}
      {r && r !== 'loading' && !r.error && <Recommendation r={r} on={on} showReflection={showReflection} setShowReflection={setShowReflection} />}
    </Card>
  )
}

function Recommendation({ r, on, showReflection, setShowReflection }) {
  const rec = r.recommendation || {}
  const conf = { high: 'good', medium: 'coffee', low: 'neutral' }[rec.confidence] || 'neutral'
  return (
    <>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {[['Topic', rec.topic], ['Format', rec.format], ['Day', rec.day], ['Time (IST)', rec.time]].map(([k, v]) => (
          <div key={k} className={`rounded-xl px-3 py-2 ${on ? 'bg-mem-soft/60' : 'bg-cream'}`}>
            <div className="text-[11px] uppercase tracking-wide text-ink-2">{k}</div>
            <div className="mt-0.5 font-semibold capitalize leading-snug">{v || '—'}</div>
          </div>
        ))}
      </div>
      {rec.caption_idea && (
        <p className="mt-3 rounded-xl border border-dashed border-line px-3 py-2 text-sm"><span className="text-ink-2">Caption idea: </span>{rec.caption_idea}</p>
      )}
      <div className="mt-4">
        <div className="mb-1 flex items-center gap-2">
          <h4 className="text-sm font-semibold">Why</h4>
          {rec.confidence && <Pill tone={conf}>{rec.confidence} confidence</Pill>}
        </div>
        <ul className="list-disc space-y-1 pl-5 text-sm">{(rec.reasons || []).map((x, i) => <li key={i}>{x}</li>)}</ul>
      </div>
      {rec.avoid?.length > 0 && (
        <div className="mt-3">
          <h4 className="mb-1 text-sm font-semibold">Avoid</h4>
          <ul className="list-disc space-y-1 pl-5 text-sm text-ink-2">{rec.avoid.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </div>
      )}
      <ErrorNote errors={r.errors} />
      {on && (
        <div className="mt-5 space-y-3 border-t border-mem-line pt-4">
          {r.reflection && (
            <div>
              <button onClick={() => setShowReflection(!showReflection)} className="text-xs font-semibold uppercase tracking-wider text-mem">
                {showReflection ? '▾' : '▸'} Hindsight reflection
              </button>
              {showReflection && <p className="mt-2 whitespace-pre-wrap rounded-xl bg-mem-soft/50 p-3 text-[13px] leading-relaxed">{r.reflection}</p>}
            </div>
          )}
          <MemoryList memories={r.memories} title="Past posts it reasoned over" empty="No post memories. Load history first." />
        </div>
      )}
      {!on && <p className="mt-4 text-xs text-ink-2">No memory: generic best practice, not your audience.</p>}
    </>
  )
}
