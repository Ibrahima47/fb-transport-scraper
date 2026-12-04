"""Serveurs factices pour les tests : une fausse API back-end et un faux Facebook."""

from __future__ import annotations

import base64
import html
import json
import threading
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
IDENTIFIANTS = {"identifiant": "+221771234567", "motDePasse": "Scraper@!*"}


def date_fr(dt: datetime) -> str:
    return f"{JOURS[dt.weekday()]} {dt.day} {MOIS[dt.month - 1]} {dt.year} à {dt:%H:%M}"


def _demarrer(handler) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


# --------------------------------------------------------------------------- #
#  Fausse API (même contrat que /v3/api-docs du back-end)
# --------------------------------------------------------------------------- #

class FausseApi:
    def __init__(self):
        self.db: list[dict] = []
        self.jetons: set[str] = set()
        self.expirer_prochain_post = False
        self.connexions = 0
        api = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _rep(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b)

            def _auth(self):
                t = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
                if t not in api.jetons:
                    return False
                if api.expirer_prochain_post and self.command == "POST":
                    api.expirer_prochain_post = False
                    api.jetons.discard(t)
                    return False
                return True

            def do_POST(self):
                corps = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                chemin = urlparse(self.path).path
                if chemin == "/api/auth/login":
                    if corps == IDENTIFIANTS:
                        api.connexions += 1
                        t = str(uuid.uuid4())
                        api.jetons.add(t)
                        return self._rep(200, {"status": 200, "results": {"accessToken": t}})
                    return self._rep(401, {"status": 401, "message": "Identifiants invalides"})
                if not self._auth():
                    return self._rep(401, {"status": 401, "message": "Jeton invalide"})
                err = {}
                if not 5 <= len(corps.get("description") or "") <= 5000:
                    err["description"] = "taille"
                if corps.get("reseau") not in ("DDD", "AFTU", "BRT", "TER"):
                    err["reseau"] = "Le réseau doit être DDD, AFTU, BRT ou TER"
                imgs = corps.get("imagesBase64") or []
                if len(imgs) > 5 or any(i.startswith("data:") or len(base64.b64decode(i)) > 1_000_000 for i in imgs):
                    err["imagesBase64"] = "invalide"
                if err:
                    return self._rep(400, {"status": 400, "type": "VALIDATION_ERROR", "errors": err})
                rec = {"id": str(uuid.uuid4()), **corps}
                api.db.append(rec)
                return self._rep(201, {"status": 201, "results": rec})

            def do_GET(self):
                if not self._auth():
                    return self._rep(401, {"status": 401})
                q = parse_qs(urlparse(self.path).query)
                page, taille = int(q.get("page", ["0"])[0]), int(q.get("taille", ["20"])[0])
                reseau = q.get("reseau", [None])[0]
                items = [r for r in api.db if not reseau or r["reseau"] == reseau]
                nb_pages = (len(items) + taille - 1) // taille
                return self._rep(200, {"status": 200, "results": items[page * taille:(page + 1) * taille],
                                       "pagination": {"currentPage": page, "totalPages": nb_pages,
                                                      "totalItems": len(items), "first": page == 0,
                                                      "last": page >= nb_pages - 1}})

        self.srv = _demarrer(H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}/api"

    def arreter(self):
        self.srv.shutdown()


# --------------------------------------------------------------------------- #
#  Faux Facebook : reproduit ce que le scraper lit sur les vraies pages
#  (aria-posinset, data-ad-preview, « En voir plus », infobulle de date au survol,
#  lien permanent posé au survol, aria-label des compteurs, photos).
# --------------------------------------------------------------------------- #

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 600  # suffisant pour la vérification de signature

SCRIPT = """
document.addEventListener('mouseover', e => {
  const a = e.target.closest('a.date'); if (!a || document.querySelector('[role=tooltip]')) return;
  a.href = a.dataset.perma;
  const t = document.createElement('div'); t.setAttribute('role', 'tooltip');
  t.textContent = a.dataset.date; t.style.cssText = 'position:fixed;top:60px;left:10px;background:#333;color:#fff';
  document.body.appendChild(t);
});
document.addEventListener('mouseout', e => {
  if (e.target.closest('a.date')) document.querySelectorAll('[role=tooltip]').forEach(t => t.remove());
});
document.addEventListener('click', e => {
  const b = e.target.closest('.voirplus'); if (!b) return;
  const m = b.closest('[data-ad-preview]'); m.textContent = m.dataset.complet;
});
"""


class FauxFacebook:
    def __init__(self):
        self.pages: dict[str, list[dict]] = {}  # slug -> publications, dans l'ordre du fil
        fb = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                chemin = urlparse(self.path).path.strip("/")
                if chemin.startswith("img/"):
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.end_headers()
                    self.wfile.write(JPEG + chemin.encode())  # contenu différent par image
                    return
                if chemin not in fb.pages:
                    self.send_response(404)
                    self.end_headers()
                    return
                corps = fb.rendre(chemin).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(corps)

        self.srv = _demarrer(H)
        self.base = f"http://127.0.0.1:{self.srv.server_port}"

    def rendre(self, slug: str) -> str:
        blocs = []
        for i, p in enumerate(self.pages[slug], start=1):
            imgs = "".join(f'<a href="/photo/?fbid={p["id"]}{k}"><img src="/img/{p["id"]}_{k}.jpg" '
                           f'width="280" height="180"></a>' for k in range(p.get("images", 0)))
            court = html.escape(p["texte"][:40])
            blocs.append(f"""
<div aria-posinset="{i}" style="margin:24px;width:640px;min-height:700px;border:1px solid #ccc">
  <div style="height:64px">
    <a href="/{slug}">Page {slug}</a><br>
    <a class="date" href="/{slug}" data-date="{date_fr(p['dt'])}"
       data-perma="/{slug}/posts/pfbid{p['id']}?__cft__[0]=AZ{i}&__tn__=%2CO%2CP-R">
       <span style="display:inline-block;width:13px;height:13px;background:#999"></span></a>
  </div>
  <div data-ad-preview="message" data-complet="{html.escape(p['texte'])}">{court}…
    <div role="button" class="voirplus">En voir plus</div></div>
  {imgs}
  <div aria-label="J’aime : {p.get('likes', 0)} personnes"></div>
  <div aria-label="Commenter la publication de {slug}, {p.get('commentaires', 0)} commentaires"></div>
  <div aria-label="Partager la publication de {slug}, {p.get('partages', 0)} partages"></div>
</div>""")
        return (f"<!doctype html><html><head><meta charset='utf-8'></head><body style='margin:0'>"
                f"<div role='banner' style='position:fixed;top:0;height:56px;width:100%;background:#fff;"
                f"z-index:10'>Facebook</div><div style='height:70px'></div><div role='feed'>{''.join(blocs)}</div>"
                f"<div style='height:1500px'></div><script>{SCRIPT}</script></body></html>")

    def arreter(self):
        self.srv.shutdown()
