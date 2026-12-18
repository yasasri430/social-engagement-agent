"""Deterministic generator for backend/data/seed.json.

Produces ~4 weeks of synthetic Instagram history for "Kaapi Kulture" with
patterns deliberately baked in so that memory-driven learning is visible:

* Behind-the-scenes reels and brewing-tips carousels outperform.
* Offer posts underperform.
* Fri/Sat 6-8pm IST is the best slot; Monday morning is the worst.
* 6 repeat commenters with distinct histories.
* 10 manager edits that teach the brand voice.

Run:  python backend/data/generate_seed.py
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

RNG = random.Random(42)
IST = timezone(timedelta(hours=5, minutes=30))
START = datetime(2026, 11, 16, tzinfo=IST)  # Monday
DAYS = 28
OUT = Path(__file__).with_name("seed.json")

SIGN = "– Team Kaapi"

# ---------------------------------------------------------------- posts ----
TOPIC_MULT = {
    "behind-the-scenes": 1.55,
    "brewing tips": 1.45,
    "new launch": 1.15,
    "customer stories": 1.0,
    "coffee origin": 0.9,
    "offers": 0.5,
}
FORMAT_MULT = {"reel": 1.3, "carousel": 1.2, "static": 0.8, "story": 0.6}

CAPTIONS = {
    "behind-the-scenes": [
        "5am at the roastery. This is what 12 kg of Attikan Estate sounds like when it hits first crack.",
        "Meet Shankar anna, our head roaster for 14 years. He can tell a roast by smell alone.",
        "From green bean to your cup: a day inside our Bengaluru roastery.",
        "Cupping Friday! The team blind-tastes every new batch before it ships.",
        "Packing day chaos. Every pouch is hand-sealed and nitrogen-flushed.",
        "Why our roaster is named 'Ammu' (and why she runs hot on Mondays).",
    ],
    "brewing tips": [
        "Pour-over ratio cheat sheet: 1:16, 94°C, 3 minutes. Swipe for the full guide.",
        "French press too muddy? It's your grind. Swipe to fix it in 30 seconds.",
        "Moka pot mistakes everyone makes (we made all of them).",
        "Cold brew at home: 1:8 ratio, 16 hours, zero bitterness.",
        "Filter kaapi decoction, the way paati made it. Step-by-step.",
        "Aeropress inverted vs standard: which one wins? Swipe.",
    ],
    "new launch": [
        "NEW: Coorg Honey Process. Notes of jaggery, red apple and cocoa nib.",
        "Monsoon Malabar is BACK. Limited batch, 400 bags only.",
        "Introducing Cold Brew Bags: steep overnight, wake up to coffee.",
        "Baba Budan Giri single origin just dropped. Bright, floral, citrusy.",
    ],
    "customer stories": [
        "@sneha.iyer's Sunday filter kaapi ritual made our week.",
        "A Chennai café owner on why she switched to Kaapi Kulture beans.",
        "Your home setups are better than ours. Featuring 5 of our favourites.",
        "Riya brewed our Chikmagalur Dark for her dad's 60th. Read her story.",
    ],
    "coffee origin": [
        "Chikmagalur: where Indian coffee began, with 7 smuggled seeds in 1670.",
        "Shade-grown under pepper vines: why Coorg coffee tastes the way it does.",
        "Meet the Attikan Estate farmers who grow our best-seller.",
        "What 'monsooned' coffee actually means.",
    ],
    "offers": [
        "FLAT 20% off sitewide this weekend. Code KAAPI20.",
        "Buy 2 get 1 free on all 250g pouches. Today only!",
        "Subscribe & save 15% on every monthly delivery.",
        "Free shipping on orders above ₹799 this week.",
        "Festive combo: Filter Kaapi Blend + brass dabara set at ₹1,299.",
    ],
}

# Explicit schedule: (day_offset, hour, topic, format). Chosen so every
# pattern has enough samples, then lightly shuffled noise on metrics.
SCHEDULE = [
    (0, 9, "offers", "static"), (0, 19, "coffee origin", "carousel"),
    (1, 13, "brewing tips", "carousel"), (2, 18, "customer stories", "static"),
    (3, 12, "offers", "story"), (4, 19, "behind-the-scenes", "reel"),
    (5, 18, "brewing tips", "carousel"), (5, 11, "customer stories", "story"),
    (6, 10, "coffee origin", "static"),
    (7, 8, "new launch", "static"), (7, 20, "offers", "carousel"),
    (8, 18, "brewing tips", "reel"), (9, 14, "coffee origin", "story"),
    (10, 19, "customer stories", "carousel"), (11, 19, "behind-the-scenes", "reel"),
    (12, 18, "new launch", "reel"), (12, 13, "offers", "static"),
    (13, 11, "brewing tips", "static"),
    (14, 9, "behind-the-scenes", "static"), (14, 18, "customer stories", "reel"),
    (15, 12, "offers", "story"), (16, 19, "brewing tips", "carousel"),
    (17, 16, "coffee origin", "carousel"), (18, 19, "behind-the-scenes", "reel"),
    (19, 18, "brewing tips", "carousel"), (19, 10, "offers", "static"),
    (20, 17, "new launch", "carousel"),
    (21, 8, "brewing tips", "story"), (21, 18, "coffee origin", "reel"),
    (22, 13, "customer stories", "static"), (23, 19, "offers", "reel"),
    (24, 12, "behind-the-scenes", "carousel"), (25, 19, "behind-the-scenes", "reel"),
    (26, 18, "brewing tips", "carousel"), (26, 12, "new launch", "story"),
    (27, 11, "customer stories", "carousel"), (2, 9, "brewing tips", "story"),
    (16, 8, "offers", "static"), (9, 20, "behind-the-scenes", "carousel"),
    (23, 9, "coffee origin", "static"),
]


def slot_mult(dt: datetime) -> float:
    wd, h = dt.weekday(), dt.hour
    if wd in (4, 5) and 18 <= h <= 20:
        return 1.5
    if wd == 0 and h < 12:
        return 0.55
    if 18 <= h <= 21:
        return 1.1
    if h < 12:
        return 0.85
    return 0.9


def make_posts() -> list[dict]:
    posts = []
    used = {t: 0 for t in CAPTIONS}
    for day, hour, topic, fmt in sorted(SCHEDULE):
        dt = START + timedelta(days=day, hours=hour)
        mult = TOPIC_MULT[topic] * FORMAT_MULT[fmt] * slot_mult(dt) * RNG.uniform(0.88, 1.12)
        reach = int(5200 * mult)
        likes = int(reach * RNG.uniform(0.075, 0.09))
        comments = max(2, int(likes * RNG.uniform(0.035, 0.05)))
        saves = int(likes * (0.45 if topic == "brewing tips" else 0.12) * RNG.uniform(0.85, 1.15))
        shares = int(likes * (0.18 if topic == "behind-the-scenes" else 0.06) * RNG.uniform(0.85, 1.15))
        caps = CAPTIONS[topic]
        caption = caps[used[topic] % len(caps)]
        used[topic] += 1
        posts.append({
            "id": "",  # assigned after sort
            "datetime": dt.isoformat(),
            "format": fmt,
            "topic": topic,
            "caption": caption,
            "likes": likes,
            "comments_count": comments,
            "shares": shares,
            "saves": saves,
            "reach": reach,
        })
    posts.sort(key=lambda p: p["datetime"])
    for i, p in enumerate(posts, 1):
        p["id"] = f"P{i:02d}"
    return posts


# ------------------------------------------------------------- comments ----
REPEATS: dict[str, list[tuple[str, str, str, str]]] = {
    # handle: [(preferred topic, text, sentiment, reply)]
    "priya_k": [
        ("offers", "Ordered the Coorg Honey on the 14th, still says 'processing'. Order #KK4471. Can someone check?", "negative",
         f"Hi Priya, so sorry about this. We've flagged #KK4471 with our dispatch team and will DM you a tracking link today. {SIGN}"),
        ("new launch", "Got my order finally, the Coorg Honey is incredible. But 9 days for delivery is a lot.", "mixed",
         f"Thank you for your patience, Priya, and so glad you love it. We're fixing our Bengaluru dispatch delays. {SIGN}"),
        ("offers", "Second time my order is stuck (#KK5120). Really want to keep supporting you guys but this is frustrating.", "negative",
         f"Priya, you're right to be frustrated. Our ops lead is personally tracking #KK5120 and will DM you within the hour. {SIGN}"),
        ("brewing tips", "Okay the replacement + the handwritten note made my day. Thank you team!", "positive",
         f"That means a lot, Priya. Thank you for sticking with us ☕ {SIGN}"),
        ("customer stories", "Love seeing these stories. Mine would be 'waited 2 weeks, worth it' haha", "mixed",
         f"Ha, fair! We owe you a faster one next time, Priya. {SIGN}"),
    ],
    "rahul.brews": [
        ("brewing tips", "What ratio do you recommend for the Attikan Estate on a V60? I'm getting sour cups at 1:15.", "neutral",
         f"Sour usually means under-extracted, Rahul. Go a notch finer and try 1:16 at 94°C. Tell us how it goes! {SIGN}"),
        ("brewing tips", "Went finer + 1:16 like you said. Massive difference. Sweet, chocolatey, no sourness 🔥", "positive",
         f"Yesss! That's the Attikan sweet spot. Happy brewing, Rahul ☕ {SIGN}"),
        ("behind-the-scenes", "How long do you rest beans after roasting before shipping?", "neutral",
         f"Great question! We rest 48–72 hours so the CO2 settles, then ship. Best brewed 7–21 days post-roast. {SIGN}"),
        ("brewing tips", "Moka pot people: don't tamp the basket. Learned that the hard way.", "positive",
         f"Wise words, Rahul! Level it, never tamp. {SIGN}"),
        ("new launch", "Is the Monsoon Malabar good for espresso or more of a filter coffee?", "neutral",
         f"It shines as espresso, Rahul: low acidity, heavy body. Also great as a strong South Indian filter. {SIGN}"),
        ("coffee origin", "The 7 seeds story never gets old. Baba Budan was a legend.", "positive",
         f"A true legend! Thanks for always nerding out with us, Rahul. {SIGN}"),
        ("brewing tips", "Any tips for cold brew with a coarser roast? Mine tastes flat.", "neutral",
         f"Try 1:8, steep 16 hrs in the fridge, and use a medium roast like Attikan for more brightness. {SIGN}"),
        ("behind-the-scenes", "Would love a roastery visit day for customers someday!", "positive",
         f"Noted, Rahul, and you'd be first on the list. {SIGN}"),
    ],
    "meera.sips": [
        ("new launch", "COLD BREW BAGS 😍 finally. Ordering 3 packs.", "positive",
         f"Yay! Enjoy every overnight steep, Meera ☕ {SIGN}"),
        ("brewing tips", "Can I use the cold brew bags with oat milk? Tastes a bit thin.", "neutral",
         f"Yes! Steep 2 bags in 500ml instead of 1, then add oat milk. Much richer. {SIGN}"),
        ("offers", "Will the cold brew bags be part of the sale? 👀", "neutral",
         f"Not this time, Meera, they're a small batch. But subscribers get them first! {SIGN}"),
        ("customer stories", "My summer is basically cold brew bags + mango. No regrets.", "positive",
         f"That pairing is elite, Meera. {SIGN}"),
        ("new launch", "Out of stock again?? These sell out so fast 😭", "negative",
         f"Sorry, Meera! Next batch drops in about two weeks. We'll ping you first. {SIGN}"),
    ],
    "arjun_codes_coffee": [
        ("offers", "20% off on prices you raised last month isn't really an offer.", "negative",
         f"Fair point, Arjun. Our prices moved with green coffee costs in October. We'll be clearer about that. {SIGN}"),
        ("offers", "Buy 2 get 1 but only on 250g? Feels like a clearance.", "negative",
         f"Hear you, Arjun. It's on 250g because that's what's freshest in stock right now, no clearance. {SIGN}"),
        ("coffee origin", "Okay this origin content is genuinely good. More of this, fewer discount posts.", "positive",
         f"Thank you, Arjun, noted! More stories from the farms coming. {SIGN}"),
        ("offers", "Free shipping above ₹799 is the first offer that actually makes sense.", "mixed",
         f"Glad this one works for you, Arjun. {SIGN}"),
    ],
    "sneha.iyer": [
        ("customer stories", "Omg I'm featured!! Thank you Kaapi Kulture 🥹", "positive",
         f"You made our week, Sneha! Thank you for sharing your ritual ☕ {SIGN}"),
        ("brewing tips", "Tried the paati-style decoction. My amma approved, which is a big deal.", "positive",
         f"Amma approval is the highest honour! {SIGN}"),
        ("customer stories", "Tagging you in my latte art attempts, be kind 😂", "positive",
         f"Always! Can't wait to see them, Sneha. {SIGN}"),
        ("behind-the-scenes", "Shankar anna deserves his own reel series.", "positive",
         f"He's blushing, Sneha. Maybe soon 👀 {SIGN}"),
        ("new launch", "Coorg Honey + jaggery notes = my new Sunday.", "positive",
         f"Perfect Sunday pairing, Sneha. {SIGN}"),
    ],
    "vikram_filterkaapi": [
        ("brewing tips", "Real filter kaapi needs chicory. What's the ratio in your Classic blend?", "neutral",
         f"Our Classic Filter Kaapi is 80:20 coffee to chicory, Vikram. Traditional, but not too bitter. {SIGN}"),
        ("coffee origin", "My grandfather grew coffee near Sakleshpur. Brings back memories.", "positive",
         f"What a lovely connection, Vikram. Thank you for sharing. {SIGN}"),
        ("new launch", "All these fancy single origins, but please don't forget the classic filter crowd.", "mixed",
         f"Never, Vikram! The Classic Filter blend is our heart. {SIGN}"),
        ("brewing tips", "Brass dabara or steel tumbler? Brass, always.", "positive",
         f"Brass gang, Vikram. {SIGN}"),
        ("offers", "Any combo with a brass filter set? Steel ones don't feel the same.", "neutral",
         f"Our festive combo has a brass dabara set! Link in bio, Vikram. {SIGN}"),
    ],
}

FIRST = ["aditi", "karthik", "neha", "rohan", "divya", "siddharth", "ananya", "varun", "pooja", "nikhil",
         "shreya", "aman", "ishita", "harsh", "lakshmi", "suresh", "tanvi", "manish", "deepa", "gautam",
         "kriti", "abhishek", "ritu", "sameer", "nandini", "yash", "farah", "joseph", "anjali", "prateek"]
SUFFIX = ["_", ".", "_the_", ".coffee.", "_reads_", "."]
TAIL = ["", "92", "_blr", "_hyd", ".in", "_99", "_eats", "_chn", "_mum", "x"]


def random_handle() -> str:
    a = RNG.choice(FIRST)
    b = RNG.choice(["sharma", "rao", "nair", "iyer", "menon", "patel", "reddy", "das", "k", "s", "m", "pillai"])
    return f"{a}{RNG.choice(['_', '.', ''])}{b}{RNG.choice(TAIL)}"


GENERIC = {
    "behind-the-scenes": [("This is so satisfying to watch", "positive"), ("The roaster sounds like rain 😍", "positive"),
                          ("Respect to the team waking up at 5am", "positive"), ("Can we visit the roastery?", "neutral"),
                          ("More of these reels please!", "positive"), ("Love seeing the people behind the coffee", "positive")],
    "brewing tips": [("Saving this!", "positive"), ("Finally a ratio guide that makes sense", "positive"),
                     ("What grinder do you use?", "neutral"), ("Does this work with pre-ground coffee?", "neutral"),
                     ("Tried it this morning, game changer", "positive"), ("My moka pot keeps sputtering, help", "neutral")],
    "new launch": [("Just ordered!", "positive"), ("How is it different from the Attikan?", "neutral"),
                   ("Price?", "neutral"), ("Need this in 1kg", "neutral"), ("Packaging looks gorgeous", "positive")],
    "customer stories": [("So wholesome", "positive"), ("Feature me next 😄", "positive"),
                         ("This is why I buy from you", "positive"), ("Lovely setup!", "positive")],
    "coffee origin": [("Didn't know this history!", "positive"), ("Proud of Indian coffee", "positive"),
                      ("Which estates do you source from?", "neutral"), ("Fascinating read", "positive")],
    "offers": [("Is this valid on subscriptions?", "neutral"), ("Code not working", "negative"),
               ("Meh, not a big discount", "negative"), ("Ordered!", "positive"),
               ("Delivery takes forever though", "negative"), ("Does this apply to the gift sets?", "neutral")],
}
GENERIC_REPLY = {
    "positive": [f"Thank you so much! ☕ {SIGN}", f"That made our day! {SIGN}", f"So glad you love it! {SIGN}"],
    "neutral": [f"Great question! We've sent you a DM with details. {SIGN}", f"Happy to help, DMing you now. {SIGN}"],
    "negative": [f"Sorry about this. Could you DM us your order number so we can sort it out? {SIGN}",
                 f"We hear you. Thanks for the honest feedback. {SIGN}"],
    "mixed": [f"Thanks for the honest note! {SIGN}"],
}


def make_comments(posts: list[dict]) -> list[dict]:
    comments: list[dict] = []
    by_topic: dict[str, list[dict]] = {}
    for p in posts:
        by_topic.setdefault(p["topic"], []).append(p)

    def add(post: dict, handle: str, text: str, sentiment: str, reply: str, minutes: int) -> None:
        ts = datetime.fromisoformat(post["datetime"]) + timedelta(minutes=minutes)
        comments.append({"id": "", "post_id": post["id"], "username": handle, "text": text,
                         "timestamp": ts.isoformat(), "sentiment": sentiment, "reply": reply})

    # Repeat commenters: walk their history chronologically across matching posts.
    for handle, history in REPEATS.items():
        cursor = 0
        for topic, text, sentiment, reply in history:
            cands = [p for p in by_topic[topic] if posts.index(p) >= cursor] or by_topic[topic]
            post = cands[0] if handle == "priya_k" else RNG.choice(cands[:3])
            cursor = posts.index(post) + 1
            add(post, handle, text, sentiment, reply, RNG.randint(10, 300))

    # Generic commenters, distributed by each post's engagement.
    target = 200 - len(comments)
    weights = [p["comments_count"] for p in posts]
    for _ in range(target):
        post = RNG.choices(posts, weights=weights)[0]
        text, sentiment = RNG.choice(GENERIC[post["topic"]])
        add(post, random_handle(), text, sentiment, RNG.choice(GENERIC_REPLY[sentiment]), RNG.randint(5, 900))

    comments.sort(key=lambda c: c["timestamp"])
    for i, c in enumerate(comments, 1):
        c["id"] = f"C{i:03d}"
    return comments


# --------------------------------------------------------------- edits -----
EDITS = [
    {"context": "complaint: delayed order", "comment": "My order hasn't shipped in a week!!",
     "original_draft": "Hi there! 😊🙏 We're so sorry to hear about the delay! Our team is working super hard and we promise your order will be with you soon! Thanks for your patience! ☕✨",
     "edited_reply": f"So sorry for the wait. Please DM us your order number and we'll check it right away. {SIGN}",
     "lesson": "On complaints: no emojis, short, apologise once, ask for order number via DM, sign off '– Team Kaapi'."},
    {"context": "complaint: damaged pouch", "comment": "The pouch arrived torn, beans everywhere.",
     "original_draft": "Oh no! We'll refund you immediately, no questions asked!",
     "edited_reply": f"That's not the experience we want for you. Please DM us a photo and your order number so we can make it right. {SIGN}",
     "lesson": "Never promise a refund in public before checking the order; ask for photo + order number via DM."},
    {"context": "brewing question", "comment": "What grind size for French press?",
     "original_draft": "Dear valued customer, thank you for reaching out to Kaapi Kulture. For French press brewing, we generally recommend a coarse grind size, similar to sea salt, as this allows for optimal extraction over the 4-minute steep time. Please let us know if you have any further questions!",
     "edited_reply": f"Coarse, like sea salt! Steep 4 minutes and press slowly. Happy brewing ☕ {SIGN}",
     "lesson": "Answer questions in 1-2 friendly sentences, never corporate phrases like 'dear valued customer'."},
    {"context": "praise", "comment": "Best coffee I've had in India!",
     "original_draft": "Thank you for your kind words! We appreciate your support.",
     "edited_reply": f"This made our whole team smile. Thank you! ☕ {SIGN}",
     "lesson": "On praise: warm and human, one emoji is fine, always sign off '– Team Kaapi'."},
    {"context": "complaint: pricing", "comment": "Your prices went up again?",
     "original_draft": "Actually our prices are very competitive compared to other specialty brands, you should check the market 😅",
     "edited_reply": f"Fair question. Green coffee costs rose this season and we chose not to cut quality. We'll keep being upfront about it. {SIGN}",
     "lesson": "Never argue or compare with competitors; acknowledge and be transparent."},
    {"context": "repeat customer", "comment": "Back for my third bag!",
     "original_draft": "Thanks for your order!",
     "edited_reply": f"Third bag! You're officially family now. Thank you ☕ {SIGN}",
     "lesson": "Recognise loyal/repeat customers personally."},
    {"context": "complaint: delayed order (repeat)", "comment": "Again delayed. Second time.",
     "original_draft": "Sorry for the inconvenience caused. Kindly wait 3-5 business days.",
     "edited_reply": f"You're right to be frustrated, this shouldn't happen twice. Our ops lead will DM you within the hour. {SIGN}",
     "lesson": "For repeat complaints, acknowledge the history and escalate to a named person; never 'sorry for the inconvenience'."},
    {"context": "stock question", "comment": "When is Monsoon Malabar back?",
     "original_draft": "It will be back tomorrow!",
     "edited_reply": f"Next batch is roasting soon. Turn on post notifications and you'll be first to know. {SIGN}",
     "lesson": "Never promise exact restock or delivery dates in public."},
    {"context": "offer question", "comment": "Does KAAPI20 work on subscriptions?",
     "original_draft": "Hey!!! 🎉🎉 Yes it does!!! Grab it now before it's gone!!! 🔥🔥",
     "edited_reply": f"It doesn't, but subscriptions already save you 15% every month. {SIGN}",
     "lesson": "No hype, no exclamation spam, no salesy urgency."},
    {"context": "customer photo", "comment": "Look at my brew setup!",
     "original_draft": "Nice!",
     "edited_reply": f"That setup is gorgeous. Mind if we feature it on our stories? ☕ {SIGN}",
     "lesson": "Engage with UGC: compliment specifically and invite to be featured."},
]

PENDING = [
    {"id": "N01", "post_id": "P40", "username": "priya_k",
     "text": "Ordered the Chikmagalur Dark 6 days ago and it still hasn't shipped. Order #KK6032. Is this going to be a pattern?",
     "sentiment": "negative"},
    {"id": "N02", "post_id": "P39", "username": "rahul.brews",
     "text": "Is the Attikan Estate good for an Aeropress? What grind and steep time would you suggest?",
     "sentiment": "neutral"},
    {"id": "N03", "post_id": "P38", "username": "meera.sips",
     "text": "Are the cold brew bags back in stock yet??", "sentiment": "neutral"},
    {"id": "N04", "post_id": "P37", "username": "rohit.mehta_",
     "text": "Got a damaged pouch, beans spilled all over the box. I want a refund.", "sentiment": "negative"},
    {"id": "N05", "post_id": "P36", "username": "arjun_codes_coffee",
     "text": "Another discount post. Just keep the prices fair all year.", "sentiment": "negative"},
    {"id": "N06", "post_id": "P39", "username": "kavya.reddy",
     "text": "First time trying specialty coffee, which one should I start with?", "sentiment": "neutral"},
    {"id": "N07", "post_id": "P40", "username": "vikram_filterkaapi",
     "text": "Will you ever launch a decoction kit with a brass filter?", "sentiment": "neutral"},
    {"id": "N08", "post_id": "P38", "username": "sneha.iyer",
     "text": "Posted my latte art with your Coorg Honey beans! Tagged you 🥹", "sentiment": "positive"},
]


def main() -> None:
    posts = make_posts()
    comments = make_comments(posts)
    base = datetime(2026, 12, 15, 10, tzinfo=IST)
    for i, c in enumerate(PENDING):
        c["timestamp"] = (base + timedelta(hours=5 * i)).isoformat()
    edits = []
    for i, e in enumerate(EDITS, 1):
        ts = START + timedelta(days=2 * i + 1, hours=15)
        edits.append({"id": f"E{i:02d}", "timestamp": ts.isoformat(), **e})
    data = {
        "brand": {
            "name": "Kaapi Kulture",
            "handle": "@kaapikulture",
            "description": "Indian D2C specialty coffee brand roasting estate coffees from Chikmagalur, Coorg and Attikan in Bengaluru.",
            "manager": "Ananya",
        },
        "posts": posts,
        "comments": comments,
        "edits": edits,
        "pending_comments": PENDING,
    }
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {OUT}: {len(posts)} posts, {len(comments)} comments, {len(edits)} edits, {len(PENDING)} pending")


if __name__ == "__main__":
    main()
