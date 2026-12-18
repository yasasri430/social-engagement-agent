# ☕ Kaapi Kulture — a Social Media Engagement Agent that learns with Hindsight

**HackwithHyderabad 4.0 · "AI Agents That Learn Using Hindsight"**

Ananya runs community for **Kaapi Kulture**, a (fictional) Indian D2C specialty-coffee brand on Instagram.
On Day 1 an AI assistant gives her generic, forgettable advice. This agent gets better every week because
everything it sees and everything Ananya corrects goes into a **Hindsight** memory bank:

| Without memory (Day 1) | With Hindsight memory (Week 4), illustrative |
|---|---|
| “Hi there! 😊 Sorry for the delay, your order will be with you soon!” | “Priya, this is the third delay, and that's on us. Our ops lead will DM you about #KK6032 within the hour. – Team Kaapi” (it remembers #KK4471 and #KK5120, follows Ananya's no-emoji-on-complaints rule, and never promises a date) |
| “Post engaging content at peak times!” | “Behind-the-scenes **reel**, **Friday 7 pm IST**. P07 and P37 (BTS reels, Fri 7 pm) hit ~16.6–16.9k reach vs a 6.6k average. Avoid offer posts: P01 and P06 got ~1.2–1.3k.” |

---

## Features

1. **Inbox: comment reply assistant.** Each new comment → the agent *recalls* (a) this person's history,
   (b) how similar comments from others were handled, (c) Ananya's voice lessons → drafts a reply.
   Every draft shows **“memories used” chips** (grouped, the ones the LLM actually cited are highlighted).
   **Approve** retains the thread. **Edit, then approve** also retains a *voice-preference memory* plus an
   LLM-extracted one-line lesson, so the next draft is already in her voice.
2. **Planner: post planner.** “What should we post this weekend?” → Hindsight **`reflect`** over all
   post-performance memories → topic, format, day, time, caption idea and reasons that cite past posts.
3. **Insights: “What I've learned about your audience.”** One structured `reflect` (JSON schema) produces
   top topics, formats, times, underperformers, voice rules, repeat commenters, sentiment, next to
   Recharts engagement charts (by format, topic, day×time heatmap, reach over time, sentiment by week).
4. **Memory ON / OFF toggle, side by side.** Both Inbox and Planner can run the same request with
   and without memory in two columns. This is the key demo moment.

---

## Architecture

```mermaid
flowchart LR
  UI["React + Vite + Tailwind + Recharts<br/>Inbox · Planner · Insights"] -- /api --> API["FastAPI (main.py)"]
  API --> AG["agent.py<br/>prompts · drafting · planning · insights"]
  AG -- "recall / reflect" --> MEM["memory.py<br/>Hindsight wrapper"]
  API -- "retain (approve / edit / seed)" --> MEM
  MEM <--> HS[("Hindsight Cloud<br/>bank: kaapi-kulture<br/>mission + directives")]
  AG <--> LLM["Groq<br/>openai/gpt-oss-120b<br/>(fallback qwen/qwen3-32b)"]
  SEED["seed.py + data/seed.json<br/>4 weeks of history"] -- retain_batch --> MEM
```

```
social-engagement-agent/
├── backend/
│   ├── main.py            FastAPI app + routes
│   ├── memory.py          Hindsight wrapper: bank setup, retain_*, recall_*, reflect
│   ├── agent.py           Groq calls (retry + model fallback), prompts, draft/plan/insights
│   ├── seed.py            loads data/seed.json into Hindsight
│   ├── data/seed.json     synthetic data (40 posts, 200 comments, 10 edits, 8 pending)
│   ├── data/generate_seed.py  deterministic generator for seed.json
│   └── requirements.txt
├── frontend/              React dashboard (src/pages: Inbox, Planner, Insights)
└── .env.example
```

---

## How Hindsight memory is used

**One memory bank per brand** (`HINDSIGHT_BANK_ID`, default `kaapi-kulture`), created by `memory.setup_bank()` with:

- **Mission** (`reflect_mission`): the bank's purpose and the brand voice (short, warm, coffee-nerdy, no emojis on complaints, sign off “– Team Kaapi”).
- **Retain mission**: what to extract (post metrics, people + order numbers + resolutions, voice lessons; keep @handles and post IDs verbatim).
- **Disposition**: empathy 4 (customer-facing brand), skepticism and literalism 3.
- **Directives** (hard rules Hindsight enforces in `reflect`): never argue or compare with competitors; never promise refunds or dates without checking the order; always sign “– Team Kaapi”; no emojis on complaints.

### retain: what gets written

| Memory | When | Natural-language content | Tags |
|---|---|---|---|
| **Post** | seed | “Post P07 was a reel about behind-the-scenes, published Fri … at 7:00 PM IST… reach 16,875… 2.5x the account's average (a top performer).” | `type:post` `topic:*` `format:*` `slot:friday-evening` |
| **Comment thread** | seed + every **Approve** | “@priya_k commented on P12 (offers)… ‘Second time my order is stuck (#KK5120)…’ Team Kaapi replied: ‘…’” | `type:comment` `user:priya_k` `sentiment:*` `topic:*` |
| **Voice preference** | seed + every **edited Approve** | “AI draft was ‘…’. Ananya rewrote it as ‘…’. Lesson: on complaints no emojis, ask for order number via DM.” | `type:edit` `voice` `context:*` |

Each item also carries `timestamp` (so Hindsight reasons temporally), `context`, `document_id` (idempotent re-seeding) and `metadata`.
Seeding uses `aretain_batch` in batches of 20.

### recall: targeted lookups, filtered by tags (`tags_match="any_strict"`)

| Function | Query | Used by |
|---|---|---|
| `recall_commenter(user)` | person's history | Inbox: “About this person” |
| `recall_similar(text)` | similar comments + replies (own threads removed) | Inbox: “Similar past threads” |
| `recall_voice(text)` | Ananya's edits for this kind of situation | Inbox: “Ananya's voice lessons” |
| `recall_performance(q)` | top / worst / question-specific posts | Planner evidence, Insights fallback |

### reflect: reasoning over the whole bank

- **Planner**: `areflect(query, tags=["type:post"], include_facts=True)` gives a written analysis plus `based_on` memories.
  The analysis and the recalled posts go to Groq, which returns a structured recommendation citing post IDs.
- **Insights**: one `areflect(..., response_schema=INSIGHTS_SCHEMA)` gives structured JSON for the whole profile.
  If structured output is unavailable it falls back to recall + LLM. Results are cached for 10 min; Approve invalidates the cache.

### The learning loop

```
comment ─► recall (person + similar + voice) ─► draft ─► Ananya edits ─► Approve
   ▲                                                                       │
   └──────────── next draft already uses the new lesson ◄── retain thread + voice preference
```

**Memory OFF** sends the same request to the same LLM with *no* recall/reflect and no learned rules: the Day-1 agent.

---

## Setup

Prereqs: Python 3.10+ (3.11+ recommended), Node 18+, a **Hindsight Cloud** API key, a **Groq** API key.

```bash
cd social-engagement-agent
cp .env.example .env          # fill in HINDSIGHT_API_KEY and GROQ_API_KEY

# backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend
python seed.py                # loads 4 weeks of history into Hindsight (a few minutes)
uvicorn main:app --port 8000

# frontend (new terminal)
cd frontend
npm install
npm run dev                   # http://localhost:5173  (proxies /api -> :8000)
```

You can also seed from the UI with **“Load 4 weeks of history”** (progress bar in the header).

**Offline mode.** If no Hindsight key is set (or `MEMORY_BACKEND=local`), memory falls back to a small keyword store in
`backend/data/local_memory.json` and the header shows **“Local fallback”**. This exists only so the app still runs without a network.
`reflect` is Hindsight-only, so offline the agent synthesises from recall results instead. If Groq is not configured,
replies use a safe template and the UI shows the error. Hindsight or Groq failures never crash a request:
they come back in `errors[]` and appear as a yellow “Heads up” in the UI.

### Deploy (one container, one public URL)

The `Dockerfile` builds the React app and serves it from FastAPI, so the UI and API share one URL (`/` and `/api/*`).
Memory lives in Hindsight Cloud, so the container itself is stateless.

1. **Seed from your laptop once** (it writes to the same cloud bank): `cd backend && python seed.py`.
2. Deploy with these environment variables / secrets:
   `HINDSIGHT_API_KEY`, `GROQ_API_KEY`, `HINDSIGHT_BANK_ID=kaapi-kulture`, **`ALLOW_SEED=false`**
   (this hides the seed button so visitors can't wipe the bank).

**Render (free, recommended):** push this repo to GitHub → in Render choose **New → Blueprint** → pick the repo.
`render.yaml` configures a free Docker web service and asks you for `HINDSIGHT_API_KEY` and `GROQ_API_KEY`.
URL: `https://kaapi-agent.onrender.com` (or similar). The free tier sleeps after 15 min idle (about 1 min cold start),
so open the link a minute before judges do.

**Hugging Face Spaces:** Docker Spaces need an HF PRO subscription. With PRO, run `hf auth login` then `python deploy_hf.py`.

Local check: `docker build -t kaapi-agent . && docker run -p 7860:7860 --env-file .env -e ALLOW_SEED=false kaapi-agent` → http://localhost:7860

### API

| Route | Body | Returns |
|---|---|---|
| `GET /health` | | memory backend + count, LLM status, seed job |
| `POST /seed` · `GET /seed/status` | | background seeding with progress |
| `GET /comments/pending` | | unhandled comments (+ post) |
| `POST /reply/draft` | `{comment_id, use_memory}` | `draft, rationale, memories[{id,text,kind,tags,cited}], memory_groups` |
| `POST /reply/approve` | `{comment_id, final_text, original_draft}` | `retained[], edited, lesson` |
| `POST /plan` | `{question, use_memory}` | `recommendation, reflection, memories` |
| `GET /insights?refresh=` | | structured profile + supporting memories |
| `GET /metrics` | | aggregates for charts |
| `POST /demo/reset-inbox` | | puts demo comments back in the inbox |

```bash
curl -X POST localhost:8000/reply/draft -H "content-type: application/json" -d '{"comment_id":"N01","use_memory":true}'
curl -X POST localhost:8000/plan -H "content-type: application/json" -d '{"question":"What should we post this weekend?","use_memory":false}'
```

---

## Demo script (≈4 minutes)

1. **Setup (before you present):** seed, open http://localhost:5173. The header shows *◆ Hindsight · N memories*.
2. **Inbox → @priya_k** (“Ordered the Chikmagalur Dark 6 days ago… #KK6032. Is this going to be a pattern?”).
   Click **Compare with / without memory**.
   - *OFF:* a cheerful generic apology, maybe an emoji, maybe a delivery promise.
   - *ON:* recognises this as her **third** delay (#KK4471, #KK5120), no emojis, escalates to a person, asks nothing she's already given, signs “– Team Kaapi”.
     Point at the chips: **About this person** (her two earlier delays), **Ananya's voice lessons** (“for repeat complaints acknowledge the history and escalate…”).
3. **@rohit.mehta_** (damaged pouch, “I want a refund”). He's a new person, so memory has no history, but the *voice lessons* and the
   **no-refund-promises directive** still apply: “DM us a photo and your order number…”
4. **Teach it.** On **@kavya.reddy** (first-time buyer), edit the draft, e.g. make it shorter and recommend the Attikan Estate. Approve.
   The banner shows *“◆ Retained: comment thread + voice preference”* and the **lesson it learned**. That's memory being written live.
5. **Planner →** “What should we post this weekend?” in **side-by-side**.
   - *OFF:* generic “post a reel at peak times”.
   - *ON:* **behind-the-scenes reel, Friday ~7 pm IST**, citing specific posts and reach numbers, and *avoid offer posts / Monday mornings*.
     Expand **Hindsight reflection** to show the reasoning, and the post chips it used.
   - Then ask “Should we run a 20% off offer post on Monday morning?” and watch memory push back with evidence.
6. **Insights →** “What I've learned about your audience”: top topics/formats/times, voice rules (including the one you just taught),
   repeat commenters (@rahul.brews the superfan, @priya_k the delayed-orders risk). The charts below confirm the patterns are real.

**Baked-in patterns** (see `data/generate_seed.py`): BTS reels and brewing-tip carousels outperform; offers underperform;
Fri/Sat 6–8 pm IST best, Monday morning worst; 6 repeat commenters (@priya_k delayed orders ×2, @rahul.brews brewing superfan,
@meera.sips cold-brew fan, @arjun_codes_coffee discount sceptic, @sneha.iyer UGC creator, @vikram_filterkaapi filter-coffee traditionalist);
10 manager edits that teach the voice.
