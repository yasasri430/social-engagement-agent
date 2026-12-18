import { useEffect, useState } from 'react'
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { api } from '../api'
import { Avatar, Card, ErrorNote, MemoryList, Spinner } from '../components'

const fmt = (n) => (n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n))
const AXIS = { fontSize: 12, fill: '#6b5b4e' }
// Sequential blue ramp (validated default, steps 100→700) for the heatmap.
const SEQ = ['#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#1757ac', '#0e3d7e']

export default function Insights() {
  const [ins, setIns] = useState(null)
  const [insErr, setInsErr] = useState(null)
  const [loadingIns, setLoadingIns] = useState(false)
  const [metrics, setMetrics] = useState(null)
  const [mErr, setMErr] = useState(null)

  const loadInsights = async (refresh = false) => {
    setLoadingIns(true)
    setInsErr(null)
    try { setIns(await api.insights(refresh)) } catch (e) { setInsErr(e.message) } finally { setLoadingIns(false) }
  }
  useEffect(() => {
    loadInsights()
    api.metrics().then(setMetrics).catch((e) => setMErr(e.message))
  }, [])

  const i = ins?.insights || {}
  return (
    <div className="space-y-6">
      {/* -------------------------------------------- learned profile */}
      <Card
        className="border-mem-line"
        title={<span className="text-mem">◆ What I’ve learned about your audience</span>}
        subtitle={ins ? `Built with Hindsight ${ins.method === 'reflect' ? 'reflect' : 'recall + LLM'} · ${ins.memories?.length || 0} supporting memories${ins.cached ? ' · cached' : ''}` : 'Reflecting over everything in memory…'}
        right={<button onClick={() => loadInsights(true)} disabled={loadingIns} className="rounded-full border border-mem-line px-3 py-1 text-xs font-medium text-mem hover:bg-mem-soft disabled:opacity-50">↻ Re-reflect</button>}
      >
        {loadingIns && <Spinner label="Hindsight is reflecting over posts, threads and edits" />}
        <ErrorNote errors={insErr || ins?.errors} />
        {!loadingIns && ins && !Object.keys(i).length && !ins.errors?.length && (
          <p className="text-sm text-ink-2">Nothing learned yet. Click <strong>Load 4 weeks of history</strong>, then re-reflect.</p>
        )}
        {!loadingIns && Object.keys(i).length > 0 && (
          <>
            {i.headline && <p className="mb-5 text-lg font-medium leading-snug">{i.headline}</p>}
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              <Facet title="Top topics" items={i.top_topics} />
              <Facet title="Best formats" items={i.best_formats} />
              <Facet title="Best times" items={i.best_times} />
              <Facet title="Underperforms" items={i.underperformers} tone="bad" />
            </div>
            <div className="mt-4 grid gap-4 lg:grid-cols-3">
              <div className="rounded-xl bg-mem-soft/50 p-4">
                <h4 className="mb-2 text-sm font-semibold">Voice rules (from Ananya’s edits)</h4>
                <ul className="space-y-1.5 text-sm">{(i.voice_rules || []).map((v, k) => <li key={k} className="flex gap-2"><span className="text-mem">◆</span>{v}</li>)}</ul>
              </div>
              <div className="rounded-xl bg-mem-soft/50 p-4">
                <h4 className="mb-2 text-sm font-semibold">Repeat commenters</h4>
                <ul className="space-y-2.5">
                  {(i.repeat_commenters || []).map((c, k) => (
                    <li key={k} className="flex gap-2.5">
                      <Avatar handle={(c.handle || '?').replace('@', '')} />
                      <div className="text-sm">
                        <div className="font-semibold">@{(c.handle || '').replace('@', '')} {c.relationship && <span className="font-normal text-ink-2">· {c.relationship}</span>}</div>
                        <div className="text-ink-2 leading-snug">{c.summary}</div>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="rounded-xl bg-mem-soft/50 p-4">
                <h4 className="mb-2 text-sm font-semibold">Sentiment</h4>
                <p className="text-sm">{i.sentiment?.summary}</p>
                {i.sentiment?.watch_out && <p className="mt-2 text-sm text-red-800"><strong>Watch out: </strong>{i.sentiment.watch_out}</p>}
              </div>
            </div>
            <details className="mt-5">
              <summary className="cursor-pointer text-xs font-semibold uppercase tracking-wider text-mem">Show supporting memories</summary>
              <div className="mt-3 grid gap-2 md:grid-cols-2"><MemoryList memories={ins.memories} title="Memories behind these insights" /></div>
            </details>
          </>
        )}
      </Card>

      {/* -------------------------------------------- raw metrics */}
      <ErrorNote errors={mErr} />
      {metrics && <Charts m={metrics} />}
    </div>
  )
}

function Facet({ title, items = [], tone }) {
  return (
    <div className={`rounded-xl p-4 ${tone === 'bad' ? 'bg-red-50/60' : 'bg-mem-soft/50'}`}>
      <h4 className="mb-2 text-sm font-semibold">{title}</h4>
      <ol className="space-y-2">
        {items.slice(0, 3).map((x, k) => (
          <li key={k} className="text-sm">
            <div className="font-medium capitalize">{x.name}</div>
            <div className="text-xs leading-snug text-ink-2">{x.evidence}</div>
          </li>
        ))}
      </ol>
    </div>
  )
}

/* ================================================================ charts */
function Charts({ m }) {
  const t = m.totals
  return (
    <div className="viz-root space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[['Posts (4 weeks)', t.posts], ['Comments', t.comments], ['Total reach', fmt(t.reach)], ['Avg engagement', `${t.avg_engagement}%`]].map(([k, v]) => (
          <div key={k} className="rounded-2xl border border-line bg-white px-4 py-3">
            <div className="text-xs text-ink-2">{k}</div>
            <div className="mt-1 text-2xl font-semibold tabular-nums">{v}</div>
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title="Average reach by format" subtitle="Reels and carousels win" rows={m.by_format} cols={['name', 'posts', 'avg_reach', 'avg_engagement']}>
          <HBar data={m.by_format} />
        </ChartCard>
        <ChartCard title="Average reach by topic" subtitle="Offers underperform" rows={m.by_topic} cols={['name', 'posts', 'avg_reach', 'avg_saves']}>
          <HBar data={m.by_topic} />
        </ChartCard>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_1.4fr]">
        <ChartCard title="When to post: average reach" subtitle="Day × time of day (IST). Darker = more reach" rows={m.heatmap} cols={['day', 'slot', 'posts', 'avg_reach']}>
          <Heatmap cells={m.heatmap} />
        </ChartCard>
        <ChartCard title="Reach over time" subtitle="Each point is a post" rows={m.timeline} cols={['id', 'date', 'topic', 'format', 'reach']}>
          <ResponsiveContainer width="100%" height={250}>
            <LineChart data={m.timeline} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
              <CartesianGrid stroke="var(--grid)" vertical={false} />
              <XAxis dataKey="date" tick={AXIS} tickFormatter={(d) => d.slice(5)} minTickGap={24} axisLine={false} tickLine={false} />
              <YAxis tick={AXIS} tickFormatter={fmt} axisLine={false} tickLine={false} />
              <Tooltip content={<PostTip />} cursor={{ stroke: '#b9ab9c', strokeDasharray: '3 3' }} />
              <Line isAnimationActive={false} type="linear" dataKey="reach" stroke="var(--series-1)" strokeWidth={2} dot={{ r: 3.5, fill: '#fff', strokeWidth: 2 }} activeDot={{ r: 5 }} />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      <ChartCard title="Comment sentiment by week" subtitle="Count of comments per ISO week" rows={m.sentiment} cols={['week', 'positive', 'neutral', 'mixed', 'negative']}>
        <ResponsiveContainer width="100%" height={230}>
          <BarChart data={m.sentiment} margin={{ top: 8, right: 12, left: -8, bottom: 0 }} barCategoryGap="30%">
            <CartesianGrid stroke="var(--grid)" vertical={false} />
            <XAxis dataKey="week" tick={AXIS} axisLine={false} tickLine={false} />
            <YAxis tick={AXIS} axisLine={false} tickLine={false} allowDecimals={false} />
            <Tooltip cursor={{ fill: 'rgba(42,30,23,.04)' }} contentStyle={{ borderRadius: 12, borderColor: '#e8dfd3', fontSize: 12 }} />
            <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} formatter={(v) => <span style={{ color: "#2a1e17" }}>{v}</span>} />
            {[['positive', 'var(--pos)'], ['neutral', 'var(--neu)'], ['mixed', 'var(--mix)'], ['negative', 'var(--neg)']].map(([k, c], idx, arr) => (
              <Bar isAnimationActive={false} key={k} dataKey={k} stackId="s" fill={c} stroke="#fff" strokeWidth={2}
                radius={idx === arr.length - 1 ? [4, 4, 0, 0] : 0} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </ChartCard>
    </div>
  )
}

function ChartCard({ title, subtitle, rows, cols, children }) {
  const [table, setTable] = useState(false)
  return (
    <Card
      title={title}
      subtitle={subtitle}
      right={<button onClick={() => setTable(!table)} className="text-xs text-ink-2 hover:text-coffee">{table ? 'Chart' : 'Table'}</button>}
    >
      {table ? (
        <div className="max-h-[260px] overflow-auto">
          <table className="w-full text-left text-xs tabular-nums">
            <thead className="sticky top-0 bg-white text-ink-2"><tr>{cols.map((c) => <th key={c} className="py-1 pr-3 font-medium">{c.replace('_', ' ')}</th>)}</tr></thead>
            <tbody>{rows.map((r, k) => <tr key={k} className="border-t border-line">{cols.map((c) => <td key={c} className="py-1 pr-3">{r[c]}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) : children}
    </Card>
  )
}

function HBar({ data }) {
  return (
    <ResponsiveContainer width="100%" height={Math.max(160, data.length * 38)}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 44, left: 8, bottom: 0 }}>
        <CartesianGrid stroke="var(--grid)" horizontal={false} />
        <XAxis type="number" tick={AXIS} tickFormatter={fmt} axisLine={false} tickLine={false} />
        <YAxis type="category" dataKey="name" tick={{ ...AXIS, fill: '#2a1e17' }} width={120} axisLine={false} tickLine={false} />
        <Tooltip content={<GroupTip />} cursor={{ fill: 'rgba(42,30,23,.04)' }} />
        <Bar isAnimationActive={false} dataKey="avg_reach" fill="var(--series-1)" radius={[0, 4, 4, 0]} barSize={16}
          label={{ position: 'right', formatter: fmt, fontSize: 11, fill: '#6b5b4e' }} />
      </BarChart>
    </ResponsiveContainer>
  )
}

function Heatmap({ cells }) {
  const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
  const slots = ['Morning (8–12)', 'Afternoon (12–17)', 'Evening (17–21)']
  const max = Math.max(...cells.map((c) => c.avg_reach))
  const get = (d, s) => cells.find((c) => c.day === d && c.slot === s)
  return (
    <div className="grid grid-cols-[auto_repeat(3,1fr)] gap-0.5 text-xs">
      <div />
      {slots.map((s) => <div key={s} className="pb-1 text-center text-ink-2">{s.split(' ')[0]}</div>)}
      {days.map((d) => (
        <Row key={d} d={d} slots={slots} get={get} max={max} />
      ))}
    </div>
  )
}

function Row({ d, slots, get, max }) {
  return (
    <>
      <div className="pr-2 py-2 text-right font-medium text-ink">{d}</div>
      {slots.map((s) => {
        const c = get(d, s)
        if (!c) return <div key={s} className="rounded bg-[#f4f1ec]" title={`${d} ${s}: no posts`} />
        const step = Math.min(SEQ.length - 1, Math.floor((c.avg_reach / max) * SEQ.length))
        return (
          <div key={s} title={`${d} ${s}: avg reach ${c.avg_reach.toLocaleString()} across ${c.posts} post(s)`}
            className="flex items-center justify-center rounded py-2 tabular-nums font-medium transition hover:ring-2 hover:ring-ink/30"
            style={{ background: SEQ[step], color: step >= 3 ? '#fff' : '#2a1e17' }}>
            {fmt(c.avg_reach)}
          </div>
        )
      })}
    </>
  )
}

function TipBox({ children }) {
  return <div className="rounded-xl border border-line bg-white px-3 py-2 text-xs shadow-md">{children}</div>
}
function GroupTip({ active, payload }) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <TipBox>
      <div className="font-semibold capitalize">{p.name}</div>
      <div>Avg reach <strong>{p.avg_reach.toLocaleString()}</strong></div>
      <div>Avg engagement {p.avg_engagement}% · {p.posts} posts</div>
    </TipBox>
  )
}
function PostTip({ active, payload }) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <TipBox>
      <div className="font-semibold">{p.id} · {p.date}</div>
      <div className="capitalize">{p.format} · {p.topic}</div>
      <div>Reach <strong>{p.reach.toLocaleString()}</strong> · eng {p.engagement}%</div>
    </TipBox>
  )
}
