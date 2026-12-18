import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
import Inbox from './pages/Inbox'
import Planner from './pages/Planner'
import Insights from './pages/Insights'

const TABS = [
  { id: 'inbox', label: 'Inbox', hint: 'Reply to comments' },
  { id: 'planner', label: 'Planner', hint: 'What to post next' },
  { id: 'insights', label: 'Insights', hint: "What I've learned" },
]

export default function App() {
  const fromHash = () => (TABS.some((t) => t.id === location.hash.slice(1)) ? location.hash.slice(1) : 'inbox')
  const [tab, setTabState] = useState(fromHash)
  const setTab = (id) => { location.hash = id; setTabState(id) }
  useEffect(() => {
    const onHash = () => setTabState(fromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const [health, setHealth] = useState(null)
  const [healthErr, setHealthErr] = useState(null)
  const [seedJob, setSeedJob] = useState(null)
  const poll = useRef(null)

  const refreshHealth = useCallback(async () => {
    try {
      const h = await api.health()
      setHealth(h)
      setHealthErr(null)
      if (h.seed_job?.status === 'running') setSeedJob(h.seed_job)
    } catch (e) {
      setHealthErr(e.message)
    }
  }, [])

  useEffect(() => {
    refreshHealth()
  }, [refreshHealth])

  const startSeed = async () => {
    if (!confirm('Load ~4 weeks of history (40 posts, 200 comments, 10 edits) into memory? This resets the bank.')) return
    try {
      setSeedJob(await api.seed())
      clearInterval(poll.current)
      poll.current = setInterval(async () => {
        const s = await api.seedStatus().catch(() => null)
        if (!s) return
        setSeedJob(s)
        if (s.status !== 'running') {
          clearInterval(poll.current)
          refreshHealth()
        }
      }, 1500)
    } catch (e) {
      setSeedJob({ status: 'error', message: e.message })
    }
  }
  useEffect(() => () => clearInterval(poll.current), [])

  const mem = health?.memory
  const llm = health?.llm
  const seeding = seedJob?.status === 'running'

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-line bg-cream/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-3 px-6 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-coffee text-xl text-white">☕</div>
            <div>
              <div className="font-semibold leading-tight">Kaapi Kulture</div>
              <div className="text-xs text-ink-2">Community agent for Ananya · learns with Hindsight</div>
            </div>
          </div>

          <nav className="flex gap-1 rounded-full border border-line bg-white p-1">
            {TABS.map((t) => (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                title={t.hint}
                className={`rounded-full px-4 py-1.5 text-sm font-medium transition ${
                  tab === t.id ? 'bg-coffee text-white' : 'text-ink-2 hover:text-ink'
                }`}
              >
                {t.label}
              </button>
            ))}
          </nav>

          <div className="ml-auto flex flex-wrap items-center gap-2 text-xs">
            {healthErr && <span className="rounded-full bg-red-50 px-3 py-1 text-red-800 border border-red-200">API offline</span>}
            {mem && (
              <span
                className={`rounded-full border px-3 py-1 font-medium ${
                  mem.ok ? 'border-mem-line bg-mem-soft text-mem' : 'border-red-200 bg-red-50 text-red-800'
                }`}
                title={mem.error || `bank: ${mem.bank_id}`}
              >
                ◆ {mem.backend === 'hindsight' ? 'Hindsight' : 'Local fallback'} · {mem.memories ?? '?'} memories
              </span>
            )}
            {llm && (
              <span
                className={`rounded-full border px-3 py-1 font-medium ${
                  llm.configured ? 'border-line bg-white text-ink' : 'border-amber-200 bg-amber-50 text-amber-900'
                }`}
              >
                {llm.configured ? `Groq · ${llm.model.split('/').pop()}` : 'LLM key missing'}
              </span>
            )}
            {health?.allow_seed !== false && <button
              onClick={startSeed}
              disabled={seeding}
              className="rounded-full bg-ink px-3.5 py-1.5 font-medium text-white hover:bg-coffee disabled:opacity-60"
            >
              {seeding ? `Seeding ${seedJob.done}/${seedJob.total || '…'}` : 'Load 4 weeks of history'}
            </button>}
          </div>
        </div>
        {seedJob && seedJob.status !== 'idle' && (
          <div className="mx-auto max-w-7xl px-6 pb-2 text-xs text-ink-2">
            {seeding && (
              <div className="h-1 w-full overflow-hidden rounded bg-line">
                <div
                  className="h-full bg-mem transition-all"
                  style={{ width: `${seedJob.total ? (100 * seedJob.done) / seedJob.total : 3}%` }}
                />
              </div>
            )}
            {seedJob.status === 'done' && <span className="text-mem">✓ Memory seeded: {seedJob.result?.retained} memories retained.</span>}
            {seedJob.status === 'error' && <span className="text-red-700">Seeding failed: {seedJob.message}</span>}
          </div>
        )}
      </header>

      <main className="mx-auto max-w-7xl px-6 py-6">
        {tab === 'inbox' && <Inbox onMemoryChanged={refreshHealth} />}
        {tab === 'planner' && <Planner />}
        {tab === 'insights' && <Insights />}
      </main>
    </div>
  )
}
