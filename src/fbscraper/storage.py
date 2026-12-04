"""Stockage local : un fichier JSON par jour de publication, complété à chaque passage.

data/
├── posts/posts_2026-12-04.json   liste des publications du jour (on ajoute, on n'écrase pas)
└── etat.json                     heure du dernier passage réussi, par réseau
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

STATUTS_TERMINES = ("envoyée", "déjà présente", "ignorée")


def cle_post(post: dict) -> str:
    """Identifiant stable d'une publication : réseau + lien permanent,
    ou à défaut réseau + date + début du texte."""
    reseau = post.get("reseau", "")
    if post.get("url_post"):
        return f"{reseau}|{post['url_post']}"
    brut = f"{reseau}|{post.get('date_publication', '')}|{(post.get('description') or '')[:300]}"
    return "h:" + hashlib.sha1(brut.encode("utf-8")).hexdigest()


def _ecrire_json(chemin: Path, donnees) -> None:
    """Écriture atomique : jamais de fichier à moitié écrit si le processus est coupé."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_name(chemin.name + ".tmp")
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, chemin)


def _jours(debut: date, fin: date):
    d = debut
    while d <= fin:
        yield d
        d += timedelta(days=1)


class Stockage:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.posts_dir = self.data_dir / "posts"
        self.fichier_etat = self.data_dir / "etat.json"

    # -- fichiers du jour -------------------------------------------------------
    def fichier(self, jour: date) -> Path:
        return self.posts_dir / f"posts_{jour:%Y-%m-%d}.json"

    def lire_jour(self, jour: date) -> list[dict]:
        f = self.fichier(jour)
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []

    def ecrire_jour(self, jour: date, posts: list[dict]) -> None:
        _ecrire_json(self.fichier(jour), posts)

    def cles_connues(self, debut: date, fin: date) -> set[str]:
        return {cle_post(p) for j in _jours(debut, fin) for p in self.lire_jour(j)}

    def ajouter(self, posts: list[dict]) -> list[dict]:
        """Ajoute les publications à la fin du fichier de leur jour, sans doublon.
        Renvoie celles réellement ajoutées."""
        par_jour: dict[date, list[dict]] = {}
        for p in posts:
            par_jour.setdefault(datetime.fromisoformat(p["date_publication"]).date(), []).append(p)
        ajoutes = []
        for jour, nouveaux in sorted(par_jour.items()):
            existants = self.lire_jour(jour)
            cles = {cle_post(p) for p in existants}
            for p in nouveaux:
                if cle_post(p) not in cles:
                    existants.append(p)
                    cles.add(cle_post(p))
                    ajoutes.append(p)
            self.ecrire_jour(jour, existants)
        return ajoutes

    # -- envoi API ------------------------------------------------------------
    def en_attente(self, debut: date, fin: date) -> dict[date, list[dict]]:
        """Contenu des fichiers du jour qui ont au moins une publication pas encore envoyée."""
        res = {}
        for j in _jours(debut, fin):
            posts = self.lire_jour(j)
            if any(not str(p.get("api_statut") or "").startswith(STATUTS_TERMINES) for p in posts):
                res[j] = posts
        return res

    # -- état -------------------------------------------------------------------
    def lire_etat(self) -> dict:
        if self.fichier_etat.exists():
            return json.loads(self.fichier_etat.read_text(encoding="utf-8"))
        return {}

    def ecrire_etat(self, etat: dict) -> None:
        _ecrire_json(self.fichier_etat, etat)


def a_envoyer(post: dict) -> bool:
    return not str(post.get("api_statut") or "").startswith(STATUTS_TERMINES)
