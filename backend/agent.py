"""Agent logic: prompts + reply drafting, post planning and audience insights.

Every public function takes ``use_memory``. With memory OFF the LLM gets only the
raw question (a "Day 1" agent). With memory ON the agent first recalls/reflects
over the Hindsight bank and grounds its answer in those memories, returning
them so the UI can show exactly which memories were used.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from typing import Any

from memory import DIRECTIVES, MemoryItem, MemoryUnavailable, get_memory

log = logging.getLogger("agent")

PRIMARY_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
FALLBACK_MODEL = os.getenv("GROQ_FALLBACK_MODEL", "qwen/qwen3-32b")


class LLMUnavailable(RuntimeError):
    pass


# =================================================================== LLM layer
_groq = None


def _client():
    global _groq
    if _groq is None:
        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise LLMUnavailable("GROQ_API_KEY is not set")
        from groq import AsyncGroq

        _groq = AsyncGroq(api_key=key, timeout=60.0, max_retries=1)
    return _groq


def llm_status() -> dict[str, Any]:
    return {"provider": "groq", "model": PRIMARY_MODEL, "configured": bool(os.getenv("GROQ_API_KEY"))}


async def chat(system: str, user: str, temperature: float = 0.4, max_tokens: int = 1800) -> str:
    """Call Groq with retries, falling back to a second model."""
    client = _client()
    last: Exception | None = None
    for model in (PRIMARY_MODEL, FALLBACK_MODEL):
        for attempt in range(2):
            try:
                kwargs: dict[str, Any] = {}
                if model.startswith("openai/gpt-oss"):
                    kwargs["reasoning_effort"] = "low"
                resp = await client.chat.completions.create(
                    model=model,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                    temperature=temperature,
                    max_completion_tokens=max_tokens,
                    **kwargs,
                )
                text = resp.choices[0].message.content or ""
                text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
                if text:
                    return text
                last = LLMUnavailable("empty completion")
            except Exception as exc:
                last = exc
                log.warning("groq %s attempt %d failed: %s", model, attempt + 1, exc)
                await asyncio.sleep(0.8 * (attempt + 1))
    raise LLMUnavailable(f"LLM failed: {last}")


def parse_json(text: str) -> dict[str, Any]:
    """Extract the first JSON object from an LLM response (tolerates code fences / prose)."""
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in LLM output")
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start : i + 1])
    raise ValueError("unterminated JSON in LLM output")


async def chat_json(system: str, user: str, **kw: Any) -> dict[str, Any]:
    raw = await chat(system, user + "\n\nRespond with ONLY a JSON object, no prose.", **kw)
    try:
        return parse_json(raw)
    except (ValueError, json.JSONDecodeError):
        raw = await chat(system, user + "\n\nYour previous answer was not valid JSON. Respond with ONLY a valid JSON object.", **kw)
        return parse_json(raw)


def _mem_block(title: str, mems: list[MemoryItem]) -> str:
    if not mems:
        return f"## {title}\n(none found)\n"
    lines = "\n".join(f"- [{m.id}] {m.text}" for m in mems)
    return f"## {title}\n{lines}\n"


def _dedupe(*groups: list[MemoryItem]) -> list[MemoryItem]:
    seen: set[str] = set()
    out: list[MemoryItem] = []
    for g in groups:
        for m in g:
            key = m.id or m.text
            if key not in seen:
                seen.add(key)
                out.append(m)
    return out


def _mark_cited(mems: list[MemoryItem], cited: list[str]) -> list[dict[str, Any]]:
    cited_set = {str(c).strip("[] ") for c in cited or []}
    return [{**m.to_dict(), "cited": (m.id in cited_set)} for m in mems]


async def _safe(coro, default):
    """Run a memory op; on failure return default + error string instead of crashing."""
    try:
        return await coro, None
    except MemoryUnavailable as exc:
        return default, str(exc)


# ============================================================= reply drafting
GENERIC_SYSTEM = (
    "You are a helpful social media assistant for Kaapi Kulture, a coffee brand on Instagram. "
    "Write a reply to the customer's comment."
)

MEMORY_SYSTEM = (
    "You are the community-management agent for Kaapi Kulture, an Indian D2C specialty coffee brand on Instagram. "
    "You draft public replies to comments for Ananya, the community manager, to approve.\n"
    "You have long-term memory (below) of this commenter, of how similar comments were handled, and of voice "
    "preferences Ananya taught you by editing past drafts. Use it: recognise returning people and reference their "
    "history naturally (without being creepy), follow every learned voice lesson exactly, and obey the hard rules. "
    "Never ask for information the commenter already gave (e.g. an order number in their comment): use it instead.\n"
    "Hard rules:\n" + "\n".join(f"- {c}" for _, c in DIRECTIVES)
)


async def draft_reply(comment: dict[str, Any], post: dict[str, Any] | None, use_memory: bool) -> dict[str, Any]:
    started = time.perf_counter()
    post_desc = f"a {post['format']} about {post['topic']}: \"{post['caption']}\"" if post else "a recent post"
    comment_line = f"New comment from @{comment['username']} on {post_desc}\nComment: \"{comment['text']}\""

    memories: list[MemoryItem] = []
    errors: list[str] = []
    groups: dict[str, list[MemoryItem]] = {}
    if use_memory:
        mem = get_memory()
        (person, e1), (similar, e2), (voice, e3) = await asyncio.gather(
            _safe(mem.recall_commenter(comment["username"]), []),
            _safe(mem.recall_similar(comment["text"]), []),
            _safe(mem.recall_voice(comment["text"]), []),
        )
        errors = [e for e in (e1, e2, e3) if e]
        # "similar" should mean *other people's* threads; the person's own are already in "commenter".
        own_tag = f"user:{comment['username']}"
        similar = [m for m in similar if own_tag not in m.tags][:3]
        memories = _dedupe(person, similar, voice)
        kept = {id(m) for m in memories}
        groups = {"commenter": [m for m in person if id(m) in kept],
                  "similar": [m for m in similar if id(m) in kept],
                  "voice": [m for m in voice if id(m) in kept]}

    if use_memory:
        user = (
            f"{comment_line}\n\n"
            + _mem_block(f"Memory: history with @{comment['username']}", groups["commenter"])
            + _mem_block("Memory: how similar comments were handled", groups["similar"])
            + _mem_block("Memory: voice preferences learned from Ananya's edits", groups["voice"])
            + '\nReturn JSON: {"reply": str, "rationale": str (1-2 sentences on which memories shaped the reply), '
              '"used_memory_ids": [ids of memories you actually relied on], "is_repeat_commenter": bool}'
        )
        system = MEMORY_SYSTEM
    else:
        user = f"{comment_line}\n\nReturn JSON: {{\"reply\": str, \"rationale\": str}}"
        system = GENERIC_SYSTEM

    try:
        out = await chat_json(system, user, temperature=0.5, max_tokens=900)
        reply = str(out.get("reply", "")).strip()
        rationale = str(out.get("rationale", "")).strip()
        cited = out.get("used_memory_ids", []) or []
        llm_error = None
    except (LLMUnavailable, ValueError, json.JSONDecodeError) as exc:
        reply, rationale, cited = _offline_reply(comment, memories), "LLM unavailable: offline template used.", []
        llm_error = str(exc)

    return {
        "comment_id": comment["id"],
        "use_memory": use_memory,
        "draft": reply,
        "rationale": rationale,
        "memories": _mark_cited(memories, cited),
        "memory_groups": {k: [m.id for m in v] for k, v in groups.items()},
        "errors": errors + ([llm_error] if llm_error else []),
        "latency_ms": int((time.perf_counter() - started) * 1000),
    }


def _offline_reply(comment: dict[str, Any], memories: list[MemoryItem]) -> str:
    name = comment["username"].split(".")[0].split("_")[0].capitalize()
    if comment.get("sentiment") == "negative":
        return f"Sorry about this, {name}. Please DM us your order number and we'll sort it out. – Team Kaapi"
    return f"Thanks so much, {name}! ☕ – Team Kaapi"


async def learn_lesson(comment: dict[str, Any], original: str, edited: str) -> str:
    """Summarise what Ananya's edit teaches about the brand voice (one sentence)."""
    try:
        return (await chat(
            "You extract brand-voice rules from a community manager's edits. Answer with ONE short imperative sentence.",
            f"Comment: \"{comment['text']}\"\nAI draft: \"{original}\"\nManager's final: \"{edited}\"\n"
            "What general voice rule does this edit teach?",
            temperature=0.2, max_tokens=300,
        )).strip().strip('"')
    except LLMUnavailable:
        return "Prefer the manager's phrasing over the AI draft for comments like this."


# =============================================================== post planner
PLAN_SCHEMA_HINT = (
    '{"topic": str, "format": "reel"|"carousel"|"static"|"story", "day": str, "time": str (IST), '
    '"caption_idea": str, "reasons": [str, ... 3-4 short reasons], "avoid": [str, ...], '
    '"confidence": "low"|"medium"|"high", "used_memory_ids": [ids you relied on]}'
)


async def plan_post(question: str, use_memory: bool) -> dict[str, Any]:
    started = time.perf_counter()
    mem = get_memory()
    memories: list[MemoryItem] = []
    reflection_text = ""
    errors: list[str] = []

    if use_memory:
        reflect_q = (
            f"{question}\nBased on Kaapi Kulture's past post performance, which topic, format, day and time "
            "should we post? Cite specific past posts (IDs, reach) as evidence, and say what to avoid."
        )
        (refl, e0), (top, e1), (low, e2), (specific, e3) = await asyncio.gather(
            _safe(mem.reflect(reflect_q, tags=["type:post"]), None),
            _safe(mem.recall_performance("top performing posts with the highest reach, saves and shares"), []),
            _safe(mem.recall_performance("worst performing posts with below average reach"), []),
            _safe(mem.recall_performance(question), []),
        )
        errors = [e for e in (e0, e1, e2, e3) if e]
        if refl:
            reflection_text = refl.text
        memories = _dedupe(refl.memories if refl else [], top, specific, low)[:16]

    if use_memory:
        system = (
            "You are the content strategist agent for Kaapi Kulture (Indian D2C specialty coffee, Instagram). "
            "Recommend the next post using ONLY evidence from the brand's memory below. Every reason must cite "
            "a concrete past post (ID + metric) or pattern. Times are IST."
        )
        user = (
            f"Question from Ananya: {question}\n\n"
            + (f"## Hindsight reflection over post history\n{reflection_text}\n\n" if reflection_text else "")
            + _mem_block("Memory: relevant past posts", memories)
            + f"\nReturn JSON: {PLAN_SCHEMA_HINT}"
        )
    else:
        system = "You are a social media assistant for Kaapi Kulture, a coffee brand on Instagram."
        user = f"Question: {question}\n\nReturn JSON: {PLAN_SCHEMA_HINT}"

    try:
        rec = await chat_json(system, user, temperature=0.4, max_tokens=1400)
        cited = rec.pop("used_memory_ids", []) or []
        llm_error = None
    except (LLMUnavailable, ValueError, json.JSONDecodeError) as exc:
        rec = {"topic": "—", "format": "—", "day": "—", "time": "—", "caption_idea": "",
               "reasons": [reflection_text[:400]] if reflection_text else ["LLM unavailable."],
               "avoid": [], "confidence": "low"}
        cited, llm_error = [], str(exc)

    return {
        "question": question,
        "use_memory": use_memory,
        "recommendation": rec,
        "reflection": reflection_text,
        "memories": _mark_cited(memories, cited),
        "errors": errors + ([llm_error] if llm_error else []),
        "latency_ms": int((time.perf_counter() - started) * 1000),
    }


# ================================================================== insights
INSIGHTS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "top_topics": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "evidence": {"type": "string"}}}},
        "best_formats": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "evidence": {"type": "string"}}}},
        "best_times": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "evidence": {"type": "string"}}}},
        "underperformers": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "evidence": {"type": "string"}}}},
        "voice_rules": {"type": "array", "items": {"type": "string"}},
        "repeat_commenters": {"type": "array", "items": {"type": "object", "properties": {
            "handle": {"type": "string"}, "summary": {"type": "string"}, "relationship": {"type": "string"}}}},
        "sentiment": {"type": "object", "properties": {
            "summary": {"type": "string"}, "watch_out": {"type": "string"}}},
    },
    "required": ["headline", "top_topics", "best_formats", "best_times", "voice_rules", "repeat_commenters", "sentiment"],
}

_insights_cache: dict[str, Any] = {}
INSIGHTS_TTL = 600


async def audience_insights(refresh: bool = False) -> dict[str, Any]:
    if not refresh and _insights_cache.get("data") and time.time() - _insights_cache["at"] < INSIGHTS_TTL:
        return {**_insights_cache["data"], "cached": True}
    started = time.perf_counter()
    mem = get_memory()
    query = (
        "Summarise everything learned about Kaapi Kulture's Instagram audience: top topics, best formats, "
        "best days/times to post, what underperforms, the brand-voice rules Ananya taught through her edits, "
        "the repeat commenters (handle + what they care about + relationship status), and overall sentiment. "
        "Back each point with evidence (post IDs, metrics, comments)."
    )
    errors: list[str] = []
    data: dict[str, Any] | None = None
    memories: list[MemoryItem] = []
    method = "reflect"

    refl, err = await _safe(mem.reflect(query, response_schema=INSIGHTS_SCHEMA, budget="mid"), None)
    if err:
        errors.append(err)
    if refl:
        memories = refl.memories
        data = refl.structured
        if not data and refl.text:
            data = await _structure_with_llm(refl.text, memories, errors)
    if not data:
        # Fallback: gather memories with targeted recalls and let the LLM synthesise.
        method = "recall+llm"
        results = await asyncio.gather(
            _safe(mem.recall_performance("top performing posts highest reach"), []),
            _safe(mem.recall_performance("worst performing posts lowest reach"), []),
            _safe(mem.recall("voice preference lessons from manager edits", tags=["type:edit"], limit=10), []),
            _safe(mem.recall("repeat commenters complaints questions superfans", tags=["type:comment"], limit=12), []),
        )
        memories = _dedupe(*[r for r, _ in results])
        errors += [e for _, e in results if e]
        data = await _structure_with_llm("", memories, errors)

    out = {
        "insights": data or {},
        "memories": [m.to_dict() for m in memories[:20]],
        "method": method,
        "errors": errors,
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "cached": False,
    }
    if data:
        _insights_cache.update(data=out, at=time.time())
    return out


async def _structure_with_llm(reflection: str, memories: list[MemoryItem], errors: list[str]) -> dict[str, Any] | None:
    if not reflection and not memories:
        errors.append("No memories yet: seed the bank first.")
        return None
    try:
        return await chat_json(
            "You turn a brand's memory into an audience-insights profile. Use only the evidence given.",
            (f"## Reflection\n{reflection}\n\n" if reflection else "")
            + _mem_block("Memories", memories)
            + f"\nReturn JSON matching this JSON schema: {json.dumps(INSIGHTS_SCHEMA)}",
            temperature=0.2, max_tokens=2500,
        )
    except (LLMUnavailable, ValueError, json.JSONDecodeError) as exc:
        errors.append(str(exc))
        return None


def invalidate_insights() -> None:
    _insights_cache.clear()
