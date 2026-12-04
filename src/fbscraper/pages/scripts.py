"""Scripts JavaScript exécutés dans la page.

Ils ne contiennent AUCUN sélecteur en dur : arguments[0] est l'élément racine de la
publication, arguments[1] l'objet PublicationLocators.pour_js().
"""

EST_RENDUE = r"""
const p = arguments[0], L = arguments[1];
if (p.querySelector(L.message)) return true;
const motif = new RegExp(L.rendue, 'i');
return [...p.querySelectorAll(L.libelles)].some(e => motif.test(e.getAttribute('aria-label') || ''));
"""

DEPLIER_TEXTE = r"""
const p = arguments[0], L = arguments[1];
const msg = p.querySelector(L.message), motif = new RegExp(L.voirPlus, 'i');
let n = 0;
for (const b of p.querySelectorAll(L.bouton)) {
  if (motif.test((b.innerText || '').trim()) && (!msg || msg.contains(b))) { b.click(); n++; }
}
return n;
"""

LIENS_DATE_CANDIDATS = r"""
const p = arguments[0], L = arguments[1];
const pr = p.getBoundingClientRect();
const inv = new RegExp(L.invisibles, 'g'), exclu = new RegExp(L.exclu);
const clean = s => (s || '').replace(inv, '').trim();
const liens = [...p.querySelectorAll(L.liens)].filter(a => {
  const r = a.getBoundingClientRect();
  return r.width > 3 && r.height > 0 && r.width < L.largeurMaxDate && (r.top - pr.top) < L.hauteurEntete
         && !exclu.test(a.href) && !a.querySelector('img, image');
});
const estUnNom = a => { const t = clean(a.innerText);
  return t.length > 1 && !t.includes('\n') && !/^\d+\s?\w{0,4}$/.test(t); };
const sansNom = liens.filter(a => !estUnNom(a));
return sansNom.length ? sansNom : liens;
"""

LIRE_CONTENU = r"""
const p = arguments[0], L = arguments[1];
const inv = new RegExp(L.invisibles, 'g');
const clean = s => (s || '').replace(inv, '').trim();
const msg = p.querySelector(L.message);
const texte = msg ? clean(msg.innerText).replace(new RegExp(L.suffixe, 'i'), '') : '';
const libelles = [...p.querySelectorAll(L.libelles)].map(e => e.getAttribute('aria-label') || '');
const src = i => i.currentSrc || i.src;
let images = [...new Set([...p.querySelectorAll(L.photos)].map(src).filter(Boolean))];
if (!images.length) {
  const cdn = new RegExp(L.cdn);
  const grandes = [...p.querySelectorAll('img')]
    .filter(i => cdn.test(src(i)) && i.getBoundingClientRect().width >= L.largeurMin)
    .sort((a, b) => b.getBoundingClientRect().width - a.getBoundingClientRect().width);
  if (grandes.length) images = [src(grandes[0])];
}
return {texte: texte, libelles: libelles, images: images};
"""

IMAGE_EN_BASE64 = r"""
const src = arguments[0], done = arguments[arguments.length - 1];
fetch(src)
  .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); })
  .then(b => {
    const fr = new FileReader();
    fr.onload = () => { const s = fr.result; done({b64: s.slice(s.indexOf(',') + 1), type: b.type || null}); };
    fr.onerror = () => done({error: 'FileReader'});
    fr.readAsDataURL(b);
  })
  .catch(e => done({error: String(e)}));
"""
