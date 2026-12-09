"""Game IQ (rules-v1): original, transparent game taxonomy tagged from public listing text.

Method: case-insensitive whole-phrase matching over title + description. Each tag stores the phrases
that matched, so every label is auditable. No ML/LLM, no estimates. False positives are possible
(e.g. a description mentioning a feature it lacks); the UI shows matched phrases as evidence.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import App, AppTag, utcnow

METHOD = "rules-v1"

TAXONOMY: Dict[str, Dict[str, List[str]]] = {
    "mechanic": {
        "match-3": ["match 3", "match-3", "match three", "swap and match"],
        "merge": ["merge", "merging"],
        "idle": ["idle", "incremental", "afk", "offline earnings", "tycoon"],
        "runner": ["endless runner", "runner", "run and jump", "dash through"],
        "shooter": ["shooter", "shooting", "fps", "sniper", "gun", "guns"],
        "battle-royale": ["battle royale", "last man standing"],
        "racing": ["racing", "race", "drift", "drag race"],
        "driving-sim": ["driving", "driver", "parking", "truck simulator", "bus simulator", "car simulator"],
        "tower-defense": ["tower defense", "tower defence"],
        "card-battler": ["card battle", "deck building", "deckbuilder", "collectible card"],
        "board": ["ludo", "chess", "carrom", "checkers", "backgammon", "snakes and ladders", "dominoes"],
        "word": ["word game", "crossword", "word search", "spelling"],
        "trivia": ["trivia", "quiz"],
        "physics": ["physics", "ragdoll"],
        "simulation-life": ["life simulator", "life sim", "simulate your life", "career", "virtual family"],
        "farming": ["farm", "farming", "harvest", "crops"],
        "cooking": ["cooking", "restaurant", "chef", "kitchen", "food truck"],
        "city-builder": ["city builder", "build your city", "build your own city", "town building"],
        "hyper-casual": ["one tap", "one-tap", "tap to", "hyper casual", "hypercasual", "satisfying"],
        "asmr": ["asmr", "relaxing", "oddly satisfying", "stress relief", "anti-stress"],
        "puzzle": ["puzzle", "brain teaser", "logic game", "sudoku", "jigsaw"],
        "open-world": ["open world", "open-world", "sandbox"],
        "survival": ["survival", "survive", "zombie apocalypse"],
        "fighting": ["fighting", "fighter", "kung fu", "boxing", "wrestling"],
        "sports-cricket": ["cricket", "ipl", "psl"],
        "sports-football": ["football", "soccer"],
        "rpg": ["rpg", "role playing", "role-playing", "level up your hero", "quests"],
        "strategy": ["strategy", "conquer", "kingdom", "empire", "clash"],
        "hidden-object": ["hidden object", "find the differences", "spot the difference"],
        "makeover": ["makeover", "dress up", "salon", "fashion"],
        "pet-care": ["virtual pet", "pet care", "take care of your pet"],
    },
    "theme": {
        "cars-vehicles": ["car", "cars", "truck", "bike", "motorcycle", "vehicle", "bus", "tractor"],
        "military": ["army", "military", "soldier", "war", "commando"],
        "fantasy": ["fantasy", "dragon", "magic", "wizard", "elves"],
        "sci-fi": ["space", "alien", "galaxy", "robot", "sci-fi"],
        "horror": ["horror", "scary", "haunted", "ghost", "creepy"],
        "crime-gangster": ["gangster", "mafia", "crime", "police", "cop"],
        "animals": ["animal", "animals", "dog", "cat", "horse", "wildlife"],
        "south-asian": ["pakistan", "india", "desi", "lahore", "karachi", "cricket", "ludo", "carrom", "eid"],
        "food": ["food", "burger", "pizza", "cake", "candy"],
        "zombies": ["zombie", "zombies", "undead"],
        "cute-kids": ["kids", "toddler", "baby", "preschool", "cute"],
    },
    "monetization": {
        "ads": ["contains ads", "watch ads", "rewarded video", "ad-free", "remove ads"],
        "iap": ["in-app purchase", "in-app purchases", "in app purchases", "vip", "subscription", "gems", "coins"],
        "premium": ["no ads", "no in-app purchases", "pay once"],
    },
    # Features a listing says the game has (claims in public text, not verified by playing).
    "feature": {
        "leaderboards": ["leaderboard", "leaderboards", "global ranking", "rankings"],
        "achievements": ["achievements", "achievement", "trophies"],
        "daily-rewards": ["daily reward", "daily rewards", "daily bonus", "login bonus", "daily challenge", "daily challenges"],
        "live-events": ["live event", "live events", "limited-time event", "limited time event", "seasonal event", "special events", "weekly events"],
        "clans-guilds": ["clan", "clans", "guild", "guilds", "alliance", "alliances", "team up"],
        "chat": ["chat with", "in-game chat", "voice chat", "chat"],
        "tournaments": ["tournament", "tournaments", "championship", "esports"],
        "battle-pass": ["battle pass", "season pass", "royal pass", "elite pass"],
        "gacha-lootbox": ["gacha", "loot box", "loot boxes", "chests", "summon heroes", "card packs"],
        "customization": ["customize", "customise", "customization", "customisation", "skins", "outfits"],
        "story-campaign": ["storyline", "story mode", "chapters", "episodes", "narrative"],
        "level-editor": ["level editor", "create your own levels", "build your own levels", "user-generated"],
        "controller-support": ["controller support", "gamepad", "game controller"],
        "cloud-save": ["cloud save", "cloud saving", "sync your progress", "save your progress"],
        "cross-platform": ["cross-platform", "cross platform", "crossplay", "cross-play"],
    },
    "mode": {
        "multiplayer-online": ["online multiplayer", "multiplayer", "pvp", "play with friends", "real players"],
        "offline": ["offline", "no internet", "no wifi", "without internet"],
        "single-player": ["single player", "single-player", "story mode", "campaign"],
    },
}

_COMPILED = {scheme: {tag: [re.compile(r"\b" + re.escape(p) + r"\b") for p in phrases]
                      for tag, phrases in tags.items()} for scheme, tags in TAXONOMY.items()}


def tags_for_text(title: str, description: str) -> List[dict]:
    text = f"{title or ''}\n{description or ''}".lower()
    out = []
    for scheme, tags in _COMPILED.items():
        for tag, patterns in tags.items():
            hits = sorted({p.pattern.replace("\\b", "").replace("\\", "") for p in patterns if p.search(text)})
            if hits:
                out.append({"scheme": scheme, "tag": tag, "matched_terms": hits[:6]})
    return out


def tag_apps(db: Session, only_untagged: bool = False, limit: int = 100000) -> int:
    q = select(App).where(App.is_game.is_(True))
    if only_untagged:
        tagged = select(AppTag.app_id).distinct()
        q = q.where(App.id.notin_(tagged))
    n = 0
    for a in db.scalars(q.limit(limit)).all():
        if not (a.description or a.name):
            continue
        db.query(AppTag).filter(AppTag.app_id == a.id, AppTag.method == METHOD).delete()
        for t in tags_for_text(a.name, a.description):
            db.add(AppTag(app_id=a.id, tag=t["tag"], scheme=t["scheme"], matched_terms=t["matched_terms"],
                          method=METHOD, tagged_at=utcnow()))
        n += 1
        if n % 500 == 0:
            db.commit()
    db.commit()
    return n


def tag_map(db: Session, app_ids) -> Dict[int, List[dict]]:
    out: Dict[int, List[dict]] = defaultdict(list)
    ids = list(app_ids)
    if not ids:
        return out
    for t in db.scalars(select(AppTag).where(AppTag.app_id.in_(ids))):
        out[t.app_id].append({"tag": t.tag, "scheme": t.scheme, "matched_terms": t.matched_terms})
    return out


def opportunity(chart_apps: List[int], all_games: List[int], tags: Dict[int, List[dict]], scheme: str = "mechanic"):
    """Demand/supply heuristic: share of chart positions with a tag ÷ share of all collected games with that tag."""
    chart_c = Counter(t["tag"] for a in chart_apps for t in tags.get(a, []) if t["scheme"] == scheme)
    supply_c = Counter(t["tag"] for a in all_games for t in tags.get(a, []) if t["scheme"] == scheme)
    n_chart, n_all = max(1, len(chart_apps)), max(1, len(all_games))
    rows = []
    for tag, sup in supply_c.items():
        dem = chart_c.get(tag, 0)
        rows.append({"tag": tag, "chart_positions": dem, "chart_share": round(dem / n_chart, 3),
                     "collected_games": sup, "supply_share": round(sup / n_all, 3),
                     "demand_supply_ratio": round((dem / n_chart) / (sup / n_all), 2) if sup else None})
    return sorted(rows, key=lambda r: (r["demand_supply_ratio"] or 0, r["chart_positions"]), reverse=True)
