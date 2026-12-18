// Thin fetch wrapper around the FastAPI backend (proxied at /api).
async function request(path, options = {}) {
  let res
  try {
    res = await fetch(`/api${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
      body: options.body ? JSON.stringify(options.body) : undefined,
    })
  } catch {
    throw new Error('Backend unreachable: is uvicorn running on :8000?')
  }
  const text = await res.text()
  let data
  try { data = text ? JSON.parse(text) : null } catch { data = { detail: text } }
  if (!res.ok) throw new Error(data?.detail ? String(data.detail) : `HTTP ${res.status}`)
  return data
}

export const api = {
  health: () => request('/health'),
  seed: () => request('/seed', { method: 'POST' }),
  seedStatus: () => request('/seed/status'),
  pending: () => request('/comments/pending'),
  draft: (comment_id, use_memory) => request('/reply/draft', { method: 'POST', body: { comment_id, use_memory } }),
  approve: (comment_id, final_text, original_draft) =>
    request('/reply/approve', { method: 'POST', body: { comment_id, final_text, original_draft } }),
  resetInbox: () => request('/demo/reset-inbox', { method: 'POST' }),
  plan: (question, use_memory) => request('/plan', { method: 'POST', body: { question, use_memory } }),
  insights: (refresh = false) => request(`/insights${refresh ? '?refresh=true' : ''}`),
  metrics: () => request('/metrics'),
}
