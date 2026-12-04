"""Conversion des textes Facebook : dates, nombres, compteurs, liens."""

from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

MOIS = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "août": 8, "aout": 8, "septembre": 9, "octobre": 10,
    "novembre": 11, "décembre": 12, "decembre": 12,
}
MONTHS_EN = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"], start=1)}


def parse_fb_date(texte: str | None) -> datetime | None:
    """'Lundi 30 novembre 2026 à 11:29' ou 'Monday, November 30, 2026 at 11:29 AM' -> datetime."""
    if not texte:
        return None
    s = texte.replace(" ", " ").replace("\xa0", " ").strip()
    m = re.search(r"(\d{1,2})\s+([a-zéûè]+)\s+(\d{4})(?:\s+à\s+(\d{1,2})[:h](\d{2}))?", s, re.I)
    if m and m.group(2).lower() in MOIS:
        d, mon, y, hh, mm = m.groups()
        return datetime(int(y), MOIS[mon.lower()], int(d), int(hh or 0), int(mm or 0))
    m = re.search(r"([A-Za-z]+)\s+(\d{1,2}),\s+(\d{4})(?:\s+at\s+(\d{1,2}):(\d{2})\s*([AP]M)?)?", s)
    if m and m.group(1).lower() in MONTHS_EN:
        mon, d, y, hh, mm, ampm = m.groups()
        h = int(hh or 0)
        if ampm:
            h = h % 12 + (12 if ampm.upper() == "PM" else 0)
        return datetime(int(y), MONTHS_EN[mon.lower()], int(d), h, int(mm or 0))
    return None


def parse_count(texte: str | None) -> int | None:
    """'12' -> 12 ; '5,7 K' -> 5700 ; '1.2M' -> 1200000 ; '1 234' -> 1234."""
    if texte is None:
        return None
    s = texte.replace(" ", " ").replace("\xa0", " ").strip()
    m = re.match(r"^([\d\s.,]+)\s*([KkM]?)", s)
    if not m:
        return None
    num, unite = m.groups()
    num = num.strip()
    if unite:
        valeur = float(num.replace(" ", "").replace(",", "."))
        return int(round(valeur * (1_000 if unite.lower() == "k" else 1_000_000)))
    return int(re.sub(r"[\s.,]", "", num) or 0)


_NUM = r"(\d[\d\s \xa0.,]*\s*[KkM]?)"
_RE_REACTION = re.compile(r"^(.+?)\s*:\s*" + _NUM + r"\s+(?:personnes?|people|person)$", re.I)
_RE_COMMENTS = re.compile(_NUM + r"\s+(?:commentaires?|comments?)\b", re.I)
_RE_SHARES = re.compile(_NUM + r"\s+(?:partages?|shares?)\b", re.I)


def parse_counters(labels: list[str]) -> tuple[int, int, int]:
    """(réactions totales, commentaires, partages) à partir des aria-label d'une publication."""
    reactions: dict[str, int | None] = {}
    comments = shares = None
    for lab in labels:
        lab = lab.strip()
        if re.match(r"^(Commentaire de|Comment by|Réponse de|Reply by)", lab, re.I):
            continue  # libellés des commentaires d'internautes : ignorés
        m = _RE_REACTION.match(lab)
        if m:
            reactions[m.group(1).strip()] = parse_count(m.group(2))
            continue
        if re.match(r"^(Commenter|Leave a comment|Comment)", lab, re.I):
            m = _RE_COMMENTS.search(lab)
            if m:
                comments = parse_count(m.group(1))
        if re.match(r"^(Partager|Send this|Share)", lab, re.I):
            m = _RE_SHARES.search(lab)
            if m:
                shares = parse_count(m.group(1))
    return sum(v for v in reactions.values() if v), comments or 0, shares or 0


def nettoyer_url(href: str | None) -> str | None:
    """Retire les paramètres de suivi (__cft__, __tn__…) mais garde ceux qui identifient
    la publication (fbid, story_fbid, id, set, v…)."""
    if not href:
        return None
    u = urlparse(href)
    params = [(k, v) for k, v in parse_qsl(u.query) if not k.startswith("__") and k not in {"ref", "refid"}]
    return urlunparse(u._replace(query=urlencode(params), fragment="")) or None
