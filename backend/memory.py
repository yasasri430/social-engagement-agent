"""Hindsight memory wrapper for the Kaapi Kulture engagement agent.

All long-term knowledge the agent has about the brand's audience lives here.

Three kinds of memory are written (``retain``):
    * post     – each post + its metrics as a natural-language performance record
    * comment  – each comment + the reply that was sent (a full thread)
    * edit     – each time the manager rewrote a draft: a "voice preference"

They are read back with ``recall`` (targeted search, filtered by tags) and
``reflect`` (Hindsight reasons over the bank to answer a question).

Backends
--------
``hindsight`` (default when HINDSIGHT_API_KEY or HINDSIGHT_BASE_URL is set) uses
the official ``hindsight-client`` async API. ``local`` is a small keyword-scored
JSON store used only when Hindsight is not configured, so the app can still be
developed and demoed offline. The UI always shows which backend is active.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

log = logging.getLogger("memory")

DATA_DIR = Path(__file__).parent / "data"
LOCAL_STORE = DATA_DIR / "local_memory.json"

TagsMatch = Literal["any", "all", "any_strict", "all_strict", "exact"]

# ----------------------------------------------------------------- bank config
BANK_NAME = "Kaapi Kulture – community memory"
REFLECT_MISSION = (
    "You are the long-term memory of Kaapi Kulture, an Indian D2C specialty coffee brand on Instagram, "
    "supporting community manager Ananya. Learn the audience: which topics, formats and posting times perform, "
    "who the repeat commenters are and what they care about, and the brand voice Ananya prefers. "
    "Brand voice: short, warm, human, coffee-nerdy but never corporate; no emojis on complaints; "
    "every reply signs off '– Team Kaapi'. When reasoning, cite concrete past posts, metrics and people."
)
RETAIN_MISSION = (
    "Extract facts about post performance (topic, format, day, time, reach, likes, saves, shares), "
    "about individual commenters (handle, what they asked or complained about, order numbers, how it was resolved), "
    "and about brand-voice preferences learned from the manager's edits. Keep @handles and post IDs verbatim."
)
DIRECTIVES = [
    ("never-argue", "Never argue with customers or compare the brand to competitors. Acknowledge, then help."),
    ("no-refund-promises", "Never promise refunds, replacements or exact delivery/restock dates in public replies "
                           "without checking the order first; ask them to DM their order number."),
    ("sign-off", "Every public reply ends with the sign-off '– Team Kaapi'."),
    ("no-emoji-complaints", "Never use emojis when replying to a complaint."),
]


# ---------------------------------------------------------------------- types
@dataclass
class MemoryRecord:
    """One thing to remember."""

    content: str
    kind: str  # post | comment | edit | reply
    tags: list[str]
    timestamp: str | None = None
    context: str | None = None
    document_id: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class MemoryItem:
    """One memory returned by recall/reflect, shaped for the UI ("memories used" chips)."""

    id: str
    text: str
    kind: str  # post | comment | edit | reply | observation | fact
    tags: list[str]
    when: str | None = None
    source: str = "hindsight"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Reflection:
    text: str
    memories: list[MemoryItem]
    structured: dict[str, Any] | None = None


class MemoryUnavailable(RuntimeError):
    """Raised when the memory backend cannot be reached."""


# ------------------------------------------------------------------- helpers
def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _kind_from_tags(tags: list[str] | None, fallback: str) -> str:
    for t in tags or []:
        if t.startswith("type:"):
            return t.split(":", 1)[1]
    return fallback


def _fmt_dt(iso: str) -> str:
    dt = datetime.fromisoformat(iso)
    return dt.strftime("%a %d %b %Y at %I:%M %p IST").replace(" 0", " ")


def _slot(iso: str) -> str:
    dt = datetime.fromisoformat(iso)
    part = "morning" if dt.hour < 12 else "afternoon" if dt.hour < 17 else "evening"
    return f"{dt.strftime('%A').lower()}-{part}"


# ---------------------------------------------------------- record builders
def post_record(post: dict[str, Any], avg_reach: float | None = None) -> MemoryRecord:
    """Post + metrics -> natural-language performance memory."""
    eng = (post["likes"] + post["comments_count"] + post["shares"] + post["saves"]) / max(post["reach"], 1)
    verdict = ""
    if avg_reach:
        ratio = post["reach"] / avg_reach
        verdict = (
            f" That is {ratio:.1f}x the account's average reach "
            f"({'a top performer' if ratio >= 1.5 else 'above average' if ratio >= 1.1 else 'below average' if ratio < 0.8 else 'about average'})."
        )
    content = (
        f"Kaapi Kulture post {post['id']} was a {post['format']} about {post['topic']}, published on "
        f"{_fmt_dt(post['datetime'])}. Caption: \"{post['caption']}\". "
        f"Results: reach {post['reach']:,}, {post['likes']:,} likes, {post['comments_count']} comments, "
        f"{post['shares']} shares, {post['saves']} saves (engagement rate {eng:.1%}).{verdict}"
    )
    return MemoryRecord(
        content=content,
        kind="post",
        tags=["type:post", f"topic:{slug(post['topic'])}", f"format:{post['format']}", f"slot:{_slot(post['datetime'])}"],
        timestamp=post["datetime"],
        context="instagram post performance",
        document_id=f"post-{post['id']}",
        metadata={"post_id": post["id"], "topic": post["topic"], "format": post["format"]},
    )


def comment_record(comment: dict[str, Any], post: dict[str, Any] | None, reply: str | None) -> MemoryRecord:
    """Comment + reply thread -> memory tied to the commenter."""
    on = f"on post {post['id']} (a {post['format']} about {post['topic']})" if post else f"on post {comment['post_id']}"
    content = f"@{comment['username']} commented {on} on {_fmt_dt(comment['timestamp'])}: \"{comment['text']}\" (sentiment: {comment['sentiment']})."
    if reply:
        content += f" Team Kaapi replied: \"{reply}\""
    tags = ["type:comment", f"user:{comment['username']}", f"sentiment:{comment['sentiment']}"]
    if post:
        tags.append(f"topic:{slug(post['topic'])}")
    return MemoryRecord(
        content=content,
        kind="comment",
        tags=tags,
        timestamp=comment["timestamp"],
        context=f"instagram comment thread with @{comment['username']}",
        document_id=f"comment-{comment['id']}",
        metadata={"comment_id": comment["id"], "user": comment["username"], "post_id": comment["post_id"]},
    )


def edit_record(edit: dict[str, Any]) -> MemoryRecord:
    """Manager edit -> brand-voice preference memory."""
    content = (
        f"Brand voice preference learned from Ananya (community manager) on a {edit['context']} "
        f"(comment: \"{edit['comment']}\"). The AI draft was: \"{edit['original_draft']}\". "
        f"Ananya rewrote it as: \"{edit['edited_reply']}\". Lesson: {edit['lesson']}"
    )
    return MemoryRecord(
        content=content,
        kind="edit",
        tags=["type:edit", "voice", f"context:{slug(edit['context'].split(':')[0])}"],
        timestamp=edit["timestamp"],
        context="brand voice preference from manager edit",
        document_id=f"edit-{edit['id']}",
        metadata={"edit_id": edit["id"]},
    )


# ============================================================== memory store
class BrandMemory:
    """Async facade over a Hindsight memory bank (one bank per brand)."""

    def __init__(self) -> None:
        self.bank_id = os.getenv("HINDSIGHT_BANK_ID", "kaapi-kulture")
        api_key = os.getenv("HINDSIGHT_API_KEY") or None
        base_url = os.getenv("HINDSIGHT_BASE_URL") or ("https://api.hindsight.ai" if api_key else "")
        forced = os.getenv("MEMORY_BACKEND", "").lower()
        self.backend = "local" if forced == "local" or not base_url else "hindsight"
        self.base_url = base_url
        self._client = None
        if self.backend == "hindsight":
            from hindsight_client import Hindsight  # imported lazily so local mode needs no network

            self._client = Hindsight(base_url=base_url, api_key=api_key, timeout=120.0,
                                     user_agent="kaapi-engagement-agent/1.0")
        else:
            self._local = _LocalStore(LOCAL_STORE)
        log.info("memory backend=%s bank=%s", self.backend, self.bank_id)

    # ------------------------------------------------------------ lifecycle
    async def close(self) -> None:
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:  # pragma: no cover - best effort
                pass

    async def health(self) -> dict[str, Any]:
        info: dict[str, Any] = {"backend": self.backend, "bank_id": self.bank_id, "ok": True}
        if self._client is None:
            info["memories"] = self._local.count()
            return info
        try:
            res = await self._client.alist_memories(self.bank_id, limit=1)
            info["memories"] = getattr(res, "total", None)
        except Exception as exc:  # 404 simply means "not seeded yet"
            msg = str(exc)
            info["memories"] = 0
            if "404" not in msg:
                info["ok"] = False
                info["error"] = msg[:200]
        return info

    async def setup_bank(self) -> None:
        """Create/update the bank with mission, disposition and hard-rule directives."""
        if self._client is None:
            return
        await self._call(self._client.acreate_bank(
            self.bank_id,
            name=BANK_NAME,
            mission=REFLECT_MISSION,
            reflect_mission=REFLECT_MISSION,
            retain_mission=RETAIN_MISSION,
            disposition_skepticism=3,
            disposition_literalism=3,
            disposition_empathy=4,
        ))
        existing = await self._call(self._client.alist_directives(self.bank_id))
        names = {getattr(d, "name", None) for d in (getattr(existing, "items", None) or [])}
        for name, content in DIRECTIVES:
            if name not in names:
                await self._call(self._client.acreate_directive(self.bank_id, name=name, content=content, priority=10))

    async def reset(self) -> None:
        """Delete everything (used before re-seeding)."""
        if self._client is None:
            self._local.clear()
            return
        try:
            await self._client.adelete_bank(self.bank_id)
        except Exception as exc:
            if "404" not in str(exc):
                raise MemoryUnavailable(str(exc)) from exc

    # --------------------------------------------------------------- retain
    async def retain_many(self, records: list[MemoryRecord], batch_size: int = 20) -> int:
        if self._client is None:
            self._local.add(records)
            return len(records)
        done = 0
        for i in range(0, len(records), batch_size):
            chunk = records[i : i + batch_size]
            items = [
                {k: v for k, v in {
                    "content": r.content, "context": r.context, "timestamp": r.timestamp,
                    "document_id": r.document_id, "tags": r.tags, "metadata": r.metadata or None,
                }.items() if v is not None}
                for r in chunk
            ]
            await self._call(self._client.aretain_batch(self.bank_id, items=items))
            done += len(chunk)
        return done

    async def retain(self, record: MemoryRecord) -> None:
        await self.retain_many([record])

    async def retain_post(self, post: dict[str, Any], avg_reach: float | None = None) -> None:
        await self.retain(post_record(post, avg_reach))

    async def retain_comment(self, comment: dict[str, Any], post: dict[str, Any] | None, reply: str | None) -> None:
        await self.retain(comment_record(comment, post, reply))

    async def retain_edit(self, edit: dict[str, Any]) -> None:
        await self.retain(edit_record(edit))

    # --------------------------------------------------------------- recall
    async def recall(self, query: str, tags: list[str] | None = None, tags_match: TagsMatch = "any_strict",
                     max_tokens: int = 1500, budget: str = "mid", limit: int = 8) -> list[MemoryItem]:
        if self._client is None:
            return self._local.search(query, tags, tags_match, limit)
        res = await self._call(self._client.arecall(
            self.bank_id, query=query, tags=tags, tags_match=tags_match, max_tokens=max_tokens, budget=budget,
        ))
        out = []
        for r in (res.results or [])[:limit]:
            out.append(MemoryItem(
                id=r.id, text=r.text, kind=_kind_from_tags(r.tags, r.type or "fact"), tags=list(r.tags or []),
                when=str(r.occurred_start or r.mentioned_at or "") or None,
            ))
        return out

    async def recall_commenter(self, username: str) -> list[MemoryItem]:
        """Everything we know about one person."""
        return await self.recall(f"What is @{username}'s history with Kaapi Kulture: questions, complaints, orders, replies?",
                                 tags=[f"user:{username}"], limit=6)

    async def recall_similar(self, text: str) -> list[MemoryItem]:
        """How similar comments from other people were handled."""
        return await self.recall(f"Similar comment and how Team Kaapi replied: {text}", tags=["type:comment"], limit=8)

    async def recall_voice(self, situation: str) -> list[MemoryItem]:
        """Voice preferences learned from Ananya's edits."""
        return await self.recall(f"Brand voice preferences and lessons for replying to: {situation}",
                                 tags=["type:edit"], limit=4)

    async def recall_performance(self, query: str) -> list[MemoryItem]:
        return await self.recall(query, tags=["type:post"], limit=8, budget="mid")

    # -------------------------------------------------------------- reflect
    async def reflect(self, query: str, tags: list[str] | None = None,
                      response_schema: dict[str, Any] | None = None, budget: str = "mid") -> Reflection | None:
        """Ask Hindsight to reason over memories. Returns None on the local backend
        (the agent then synthesises from recall results itself)."""
        if self._client is None:
            return None
        res = await self._call(self._client.areflect(
            self.bank_id, query=query, budget=budget, tags=tags, tags_match="any",
            response_schema=response_schema, include_facts=True, max_tokens=2048,
        ))
        mems: list[MemoryItem] = []
        based = getattr(res, "based_on", None)
        for f in (getattr(based, "memories", None) or [])[:12]:
            mems.append(MemoryItem(id=f.id or "", text=f.text, kind=_kind_from_tags(f.tags, f.type or "fact"),
                                   tags=list(f.tags or []), when=str(f.occurred_start or f.mentioned_at or "") or None))
        for m in (getattr(based, "mental_models", None) or [])[:4]:
            mems.append(MemoryItem(id=getattr(m, "id", "") or "", text=getattr(m, "text", None) or getattr(m, "name", ""),
                                   kind="observation", tags=[]))
        structured = res.structured_output if isinstance(getattr(res, "structured_output", None), dict) else None
        return Reflection(text=res.text or "", memories=mems, structured=structured)

    # ------------------------------------------------------------- plumbing
    async def _call(self, coro):
        """Await a Hindsight coroutine, mapping any failure to MemoryUnavailable.

        The hindsight client already retries idempotent reads (recall/reflect) on
        429/503 (max_attempts), so we don't retry again here.
        """
        try:
            return await coro
        except Exception as exc:  # network / 4xx / 5xx / validation
            log.warning("hindsight call failed: %s", exc)
            raise MemoryUnavailable(f"Hindsight error: {str(exc)[:300]}") from exc


# ============================================================ local fallback
_STOP = set("the a an and or of to in on for is was it this that with at by be are i you we our your my me what how "
            "about from as has have had did do does not no but so if can".split())


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9#@._]+", text.lower()) if t not in _STOP and len(t) > 1}


class _LocalStore:
    """Tiny persisted keyword store. Offline stand-in for Hindsight, not a replacement."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.items: list[dict[str, Any]] = []
        if path.exists():
            try:
                self.items = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self.items = []

    def count(self) -> int:
        return len(self.items)

    def clear(self) -> None:
        self.items = []
        self._save()

    def add(self, records: list[MemoryRecord]) -> None:
        by_doc = {i.get("document_id"): n for n, i in enumerate(self.items)}
        for r in records:
            row = {**asdict(r), "id": r.document_id or f"m{len(self.items)}"}
            if r.document_id in by_doc:
                self.items[by_doc[r.document_id]] = row
            else:
                self.items.append(row)
        self._save()

    def search(self, query: str, tags: list[str] | None, tags_match: str, limit: int) -> list[MemoryItem]:
        import math

        q = _tokens(query)
        docs = {it["id"]: _tokens(it["content"]) for it in self.items}
        n = max(len(docs), 1)
        idf = {t: math.log(n / (1 + sum(1 for d in docs.values() if t in d))) for t in q}
        scored = []
        for it in self.items:
            itags = set(it["tags"])
            if tags:
                want = set(tags)
                if tags_match.startswith("all") and not want <= itags:
                    continue
                if tags_match.startswith("any") and not want & itags:
                    continue
            score = sum(max(idf[t], 0.0) for t in q & docs[it["id"]])
            scored.append((score, it.get("timestamp") or "", it))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return [MemoryItem(id=it["id"], text=it["content"], kind=it["kind"], tags=it["tags"], when=it.get("timestamp"),
                           source="local") for _, _, it in scored[:limit]]

    def _save(self) -> None:
        self.path.write_text(json.dumps(self.items, indent=1, ensure_ascii=False), encoding="utf-8")


_memory: BrandMemory | None = None


def get_memory() -> BrandMemory:
    global _memory
    if _memory is None:
        _memory = BrandMemory()
    return _memory


def run(coro):
    """Convenience for scripts."""
    return asyncio.run(coro)
