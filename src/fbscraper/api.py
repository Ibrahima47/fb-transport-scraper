"""Client de l'API back-end « actualités scrapées »."""

from __future__ import annotations

import base64
import json
import logging
import re
import urllib.error
import urllib.request
from urllib.parse import urlencode

log = logging.getLogger(__name__)

DESCRIPTION_MIN, DESCRIPTION_MAX = 5, 5000
IMAGE_TAILLE_MAX = 1_000_000  # octets, une fois décodée
API_MAX_IMAGES = 5


class ErreurApi(RuntimeError):
    pass


def format_image(octets: bytes) -> str | None:
    """Format réel d'après la signature binaire (l'API accepte JPEG, PNG, GIF, WebP)."""
    if octets.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if octets.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if octets[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if octets[:4] == b"RIFF" and octets[8:12] == b"WEBP":
        return "webp"
    return None


def normaliser(texte: str | None) -> str:
    return re.sub(r"\s+", " ", texte or "").strip()


def construire_payload(post: dict) -> tuple[dict | None, str | None]:
    """Publication -> corps du POST, conforme aux règles de l'API. (payload, None) ou (None, raison)."""
    description = re.sub(r"[ \t ]+", " ", post.get("description") or "")
    description = re.sub(r"\n\s*\n+", "\n\n", description).strip()[:DESCRIPTION_MAX].strip()
    if len(normaliser(description)) < DESCRIPTION_MIN:
        return None, "description vide ou trop courte"
    images: list[str] = []
    for b64 in post.get("images_base64") or []:
        try:
            octets = base64.b64decode(b64, validate=True)
        except (ValueError, TypeError):
            continue
        if len(octets) <= IMAGE_TAILLE_MAX and format_image(octets) and b64 not in images:
            images.append(b64)
    return {"description": description, "imagesBase64": images[:API_MAX_IMAGES], "reseau": post["reseau"]}, None


class ApiActualites:
    def __init__(self, base_url: str, identifiant: str, mot_de_passe: str, timeout: int = 60):
        self.base = base_url.rstrip("/")
        self.identifiant = identifiant
        self.mot_de_passe = mot_de_passe
        self.timeout = timeout
        self.jeton: str | None = None

    def _appel(self, methode, chemin, params=None, corps=None, auth=True, reessai=True):
        url = self.base + chemin + ("?" + urlencode(params) if params else "")
        data = json.dumps(corps).encode("utf-8") if corps is not None else None
        entetes = {"Content-Type": "application/json", "Accept": "application/json"}
        if auth:
            if not self.jeton:
                self.connexion()
            entetes["Authorization"] = f"Bearer {self.jeton}"
        req = urllib.request.Request(url, data=data, headers=entetes, method=methode)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                brut = r.read()
                return r.status, (json.loads(brut) if brut else None)
        except urllib.error.HTTPError as e:
            if e.code == 401 and auth and reessai:  # jeton expiré -> nouvelle connexion
                self.jeton = None
                return self._appel(methode, chemin, params, corps, auth, reessai=False)
            brut = e.read()
            try:
                return e.code, json.loads(brut)
            except ValueError:
                return e.code, {"message": brut.decode("utf-8", "replace")[:300]}

    def connexion(self) -> None:
        statut, rep = self._appel("POST", "/auth/login", corps={
            "identifiant": self.identifiant, "motDePasse": self.mot_de_passe}, auth=False)
        jeton = ((rep or {}).get("results") or {}).get("accessToken")
        if statut != 200 or not jeton:
            raise ErreurApi(f"Connexion à l'API refusée ({statut}) : {(rep or {}).get('message')}")
        self.jeton = jeton

    def lister(self, reseau: str, taille: int = 100) -> list[dict]:
        elements, page = [], 0
        while True:
            statut, rep = self._appel("GET", "/scraper/actualites-scrapees",
                                      params={"reseau": reseau, "page": page, "taille": taille})
            if statut != 200:
                raise ErreurApi(f"Liste impossible ({statut}) : {(rep or {}).get('message')}")
            elements += rep.get("results") or []
            pag = rep.get("pagination") or {}
            if pag.get("last", True) or page + 1 >= pag.get("totalPages", 0):
                return elements
            page += 1

    def inserer(self, payload: dict):
        return self._appel("POST", "/scraper/actualites-scrapees", corps=payload)


def envoyer(posts: list[dict], api: ApiActualites) -> dict[str, int]:
    """Envoie les publications (modifiées sur place : api_statut, api_id).
    Les actualités déjà présentes en base (même réseau, même description) ne sont pas renvoyées."""
    bilan = {"envoyées": 0, "déjà présentes": 0, "ignorées": 0, "erreurs": 0}
    en_base: dict[str, set[str]] = {}
    for post in posts:
        reseau = post["reseau"]
        payload, raison = construire_payload(post)
        if payload is None:
            post["api_statut"] = f"ignorée : {raison}"
            bilan["ignorées"] += 1
            log.info("API [%s] ignorée : %s", reseau, raison)
            continue
        if reseau not in en_base:
            en_base[reseau] = {normaliser(a.get("description")) for a in api.lister(reseau)}
        cle = normaliser(payload["description"])
        if cle in en_base[reseau]:
            post["api_statut"] = "déjà présente"
            bilan["déjà présentes"] += 1
            continue
        statut, rep = api.inserer(payload)
        if statut in (200, 201):
            post["api_statut"] = "envoyée"
            post["api_id"] = ((rep or {}).get("results") or {}).get("id")
            en_base[reseau].add(cle)
            bilan["envoyées"] += 1
            log.info("API [%s] envoyée (%d image(s)) : %r", reseau, len(payload["imagesBase64"]),
                     payload["description"][:60])
        else:
            details = (rep or {}).get("errors") or (rep or {}).get("message")
            post["api_statut"] = f"erreur {statut} : {details}"
            bilan["erreurs"] += 1
            log.error("API [%s] erreur %s : %s", reseau, statut, details)
    return bilan
