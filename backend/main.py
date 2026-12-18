"""FastAPI app for the Kaapi Kulture social engagement agent.

Run:  uvicorn main:app --reload --port 8000   (from backend/)
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import agent  # noqa: E402
from memory import MemoryUnavailable, get_memory  # noqa: E402
from seed import load_seed, seed_all  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("api")

STATE_FILE = Path(__file__).parent / "data" / "state.json"
# Built React app (served by this same process in production).
FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST", Path(__file__).resolve().parent.parent / "frontend" / "dist"))
# On a public deployment set ALLOW_SEED=false so visitors can't wipe the memory bank.
ALLOW_SEED = os.getenv("ALLOW_SEED", "true").lower() not in ("0", "false", "no")


# ---------------------------------------------------------------- app state
class AppState:
    """Seed data + which pending comments have been handled (persisted to disk)."""

    def __init__(self) -> None:
        self.seed = load_seed()
        self.posts = {p["id"]: p for p in self.seed["posts"]}
        self.pending = {c["id"]: c for c in self.seed["pending_comments"]}
        self.handled: dict[str, dict[str, Any]] = {}
        if STATE_FILE.exists():
            try:
                self.handled = json.loads(STATE_FILE.read_text(encoding="utf-8")).get("handled", {})
            except json.JSONDecodeError:
                self.handled = {}
        self.seed_job: dict[str, Any] = {"status": "idle", "done": 0, "total": 0, "message": ""}

    def save(self) -> None:
        STATE_FILE.write_text(json.dumps({"handled": self.handled}, indent=2, ensure_ascii=False), encoding="utf-8")


state: AppState


@asynccontextmanager
async def lifespan(_: FastAPI):
    global state
    state = AppState()
    yield
    await get_memory().close()


app = FastAPI(title="Kaapi Kulture Engagement Agent", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class StripApiPrefix:
    """Serve every route under both /x and /api/x, so the built frontend (which calls /api/...)
    works without the Vite dev proxy."""

    def __init__(self, inner) -> None:
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and (scope["path"] == "/api" or scope["path"].startswith("/api/")):
            scope = dict(scope)
            scope["path"] = scope["path"][4:] or "/"
            scope["raw_path"] = scope["path"].encode()
        await self.inner(scope, receive, send)


app.add_middleware(StripApiPrefix)


# ------------------------------------------------------------------ models
class DraftRequest(BaseModel):
    comment_id: str
    use_memory: bool = True


class ApproveRequest(BaseModel):
    comment_id: str
    final_text: str = Field(min_length=1, max_length=2200)
    original_draft: str = ""


class PlanRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    use_memory: bool = True


# ------------------------------------------------------------------ routes
@app.get("/health")
async def health() -> dict[str, Any]:
    return {"memory": await get_memory().health(), "llm": agent.llm_status(), "seed_job": state.seed_job,
            "allow_seed": ALLOW_SEED}


@app.post("/seed")
async def seed(reset: bool = True) -> dict[str, Any]:
    """Load seed history into Hindsight (runs in the background; poll /seed/status)."""
    if not ALLOW_SEED:
        raise HTTPException(403, "Seeding is disabled on this deployment (ALLOW_SEED=false).")
    if state.seed_job["status"] == "running":
        return state.seed_job

    def progress(done: int, total: int, msg: str) -> None:
        state.seed_job.update(done=done, total=total, message=msg)

    async def job() -> None:
        try:
            result = await seed_all(reset=reset, progress=progress)
            state.seed_job.update(status="done", result=result, message="seeded")
            state.handled.clear()
            state.save()
            agent.invalidate_insights()
        except Exception as exc:  # surface any failure to the UI
            log.exception("seeding failed")
            state.seed_job.update(status="error", message=str(exc)[:300])

    state.seed_job = {"status": "running", "done": 0, "total": 0, "message": "starting"}
    asyncio.create_task(job())
    return state.seed_job


@app.get("/seed/status")
async def seed_status() -> dict[str, Any]:
    return state.seed_job


@app.get("/comments/pending")
async def pending_comments(include_handled: bool = False) -> list[dict[str, Any]]:
    out = []
    for c in state.pending.values():
        handled = state.handled.get(c["id"])
        if handled and not include_handled:
            continue
        out.append({**c, "post": state.posts.get(c["post_id"]), "handled": handled})
    return sorted(out, key=lambda c: c["timestamp"], reverse=True)


@app.post("/reply/draft")
async def reply_draft(req: DraftRequest) -> dict[str, Any]:
    comment = state.pending.get(req.comment_id)
    if not comment:
        raise HTTPException(404, f"unknown comment {req.comment_id}")
    return await agent.draft_reply(comment, state.posts.get(comment["post_id"]), req.use_memory)


@app.post("/reply/approve")
async def reply_approve(req: ApproveRequest) -> dict[str, Any]:
    """Retain the final reply thread; if Ananya edited the draft, retain a voice-preference memory too."""
    comment = state.pending.get(req.comment_id)
    if not comment:
        raise HTTPException(404, f"unknown comment {req.comment_id}")
    mem = get_memory()
    final = req.final_text.strip()
    edited = bool(req.original_draft.strip()) and req.original_draft.strip() != final
    retained: list[str] = []
    errors: list[str] = []
    lesson = None
    try:
        await mem.retain_comment(comment, state.posts.get(comment["post_id"]), final)
        retained.append("comment thread")
        if edited:
            lesson = await agent.learn_lesson(comment, req.original_draft, final)
            sentiment = comment.get("sentiment", "neutral")
            await mem.retain_edit({
                "id": f"live-{comment['id']}-{int(datetime.now().timestamp())}",
                "timestamp": datetime.now().astimezone().isoformat(),
                "context": f"{'complaint' if sentiment == 'negative' else 'question' if sentiment == 'neutral' else 'praise'}"
                           f" from @{comment['username']}",
                "comment": comment["text"],
                "original_draft": req.original_draft,
                "edited_reply": final,
                "lesson": lesson,
            })
            retained.append("voice preference")
    except MemoryUnavailable as exc:
        errors.append(str(exc))

    state.handled[comment["id"]] = {"final_text": final, "edited": edited, "lesson": lesson,
                                    "at": datetime.now().astimezone().isoformat()}
    state.save()
    agent.invalidate_insights()
    return {"ok": not errors, "retained": retained, "edited": edited, "lesson": lesson, "errors": errors}


@app.post("/demo/reset-inbox")
async def reset_inbox() -> dict[str, Any]:
    """Put all pending comments back in the inbox (memories already retained are kept)."""
    state.handled.clear()
    state.save()
    return {"ok": True}


@app.post("/plan")
async def plan(req: PlanRequest) -> dict[str, Any]:
    return await agent.plan_post(req.question, req.use_memory)


@app.get("/insights")
async def insights(refresh: bool = False) -> dict[str, Any]:
    return await agent.audience_insights(refresh=refresh)


@app.get("/metrics")
async def metrics() -> dict[str, Any]:
    """Raw engagement aggregates for charts (computed from post data, not memory)."""
    posts = state.seed["posts"]
    comments = state.seed["comments"]

    def eng(p: dict[str, Any]) -> float:
        return (p["likes"] + p["comments_count"] + p["shares"] + p["saves"]) / p["reach"] * 100

    def group(key) -> list[dict[str, Any]]:
        g: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for p in posts:
            g[key(p)].append(p)
        return [{"name": k, "posts": len(v), "avg_reach": round(sum(p["reach"] for p in v) / len(v)),
                 "avg_engagement": round(sum(eng(p) for p in v) / len(v), 2),
                 "avg_saves": round(sum(p["saves"] for p in v) / len(v))} for k, v in g.items()]

    def slot(p: dict[str, Any]) -> str:
        h = datetime.fromisoformat(p["datetime"]).hour
        return "Morning (8–12)" if h < 12 else "Afternoon (12–17)" if h < 17 else "Evening (17–21)"

    day_order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    by_day = group(lambda p: datetime.fromisoformat(p["datetime"]).strftime("%a"))
    by_day.sort(key=lambda r: day_order.index(r["name"]))
    by_slot = group(slot)
    by_slot.sort(key=lambda r: ["Morning (8–12)", "Afternoon (12–17)", "Evening (17–21)"].index(r["name"]))

    # Daily heatmap-ish: reach by weekday x slot
    heat: dict[tuple[str, str], list[int]] = defaultdict(list)
    for p in posts:
        heat[(datetime.fromisoformat(p["datetime"]).strftime("%a"), slot(p))].append(p["reach"])

    timeline = [{"date": p["datetime"][:10], "id": p["id"], "reach": p["reach"], "topic": p["topic"],
                 "format": p["format"], "engagement": round(eng(p), 2)} for p in posts]

    weeks: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for c in comments:
        dt = datetime.fromisoformat(c["timestamp"])
        week = f"W{dt.isocalendar()[1]}"
        weeks[week][c["sentiment"]] += 1
    sentiment = [{"week": w, **{s: v.get(s, 0) for s in ("positive", "neutral", "mixed", "negative")}}
                 for w, v in sorted(weeks.items())]

    return {
        "totals": {"posts": len(posts), "comments": len(comments),
                   "reach": sum(p["reach"] for p in posts),
                   "avg_engagement": round(sum(eng(p) for p in posts) / len(posts), 2)},
        "by_format": sorted(group(lambda p: p["format"]), key=lambda r: -r["avg_reach"]),
        "by_topic": sorted(group(lambda p: p["topic"]), key=lambda r: -r["avg_reach"]),
        "by_day": by_day,
        "by_slot": by_slot,
        "heatmap": [{"day": d, "slot": s, "avg_reach": round(sum(v) / len(v)), "posts": len(v)}
                    for (d, s), v in heat.items()],
        "timeline": timeline,
        "sentiment": sentiment,
    }


# ------------------------------------------------------------- frontend
# Mounted last so API routes take precedence. The UI uses hash routing, so no SPA fallback is needed.
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="ui")
