"""Service page du lot 14d : un navigateur headless piloté par SAM,
avec écran direct pour l'utilisateur.

    python src/page_service.py        (lancé par page.py, pas à la main)

Protocole (contrat figé, les autres parties s'y branchent) :
- Écoute 127.0.0.1, port éphémère. Jeton aléatoire reçu par stdin
  (première ligne) ou, à défaut, variable d'environnement enfant
  MAREXGEN_PAGE_JETON ; jamais affiché, journalisé ni en argument.
  État dans <données>/page/service.json : {port, pid, jeton},
  dossier 0700 / fichier 0600 quand le système le permet.
  <données> = MAREXGEN_APP, sinon MAREXGEN_DATA, sinon ./data
  (même convention que fichiers.py / rappels.py).
- POST /action, en-tête X-Jeton, JSON {action, ...}
  -> JSON {ok, texte, url, titre, elements, ecran}. Jeton faux : 403,
  rien n'est fait. Actions : ouvrir{url}, lire, liens, cliquer{cible},
  valider{cible} (bouton qui engage, preuve d'accord exigée),
  remplir{numero, texte}, defiler, retour, fermer, stop, etat,
  clic{x, y} (coordonnées normalisées 0..1). Délai 20 s par action ;
  stop coupe l'action en cours ; fermer ferme le navigateur PUIS le
  service. Arrêt aussi après 10 min sans action ni écran regardé.
- GET /ecran?jeton=... : WebSocket RFC 6455 (implémentation stdlib,
  le paquet websockets n'est pas une dépendance du projet).
  Origin contrôlée (voir page_securite.origine_autorisee).
  Serveur -> client : frames BINAIRES JPEG seulement pour l'image,
  plus des frames TEXTE JSON bornées d'état :
    {"type":"etat","chargement":bool,"palier":"854x480",
     "img_s":30.0,"retard_ms":12,"jetees":3}
    {"type":"clic","x":0.5,"y":0.25}   (écho du clic, normalisé)
    {"type":"adresse","url":"exemple.com/chemin"}  (domaine + chemin,
     jamais les paramètres après ? ou #, 200 caractères au plus)
    {"type":"curseur","x":0.5,"y":0.25,"ms":400}   (trajet du curseur)
  Lot 14d-bis : quand un écran regarde, les actions sont montrées
  (adresse écrite avant chargement, curseur vers l'élément, clic au
  centre réel, frappe lettre par lettre, défilement doux en
  requestAnimationFrame dans la page) ; le service n'envoie que le
  point d'arrivée et la durée. Sans écran connecté, aucune attente
  ajoutée : comportement d'origine exact. Au plus ~1,5 s ajoutée par
  action ; l'animation ne fait jamais échouer l'action ; aucune
  valeur tapée dans les messages écran ni dans les journaux.
  Client -> serveur : UN octet d'accusé par image reçue (tout frame
  binaire d'au moins un octet compte), ou un message texte JSON de
  contrôle : {"action":"palier_max","valeur":"854x480"} (ou l'indice
  0..3), {"action":"batterie","valeur":true} (plafonne à 854x480),
  {"action":"pause"} / {"action":"reprise"},
  {"action":"clic","x":0.5,"y":0.25} (normalisé, cercle bien placé
  à toutes les tailles). Formes de l'agent écran acceptées aussi :
  {"type":"controle","palier_max":"854x480"|null} et
  {"type":"stats","fps":29.5,"retard_ms":42,"jetees":3,
   "palier_max":null} (mesures du front, intégrées au régulateur).
  Un accusé sans image en attente (le front accuse aussi les frames
  texte) est ignoré. Une seule image en attente, la plus récente :
  une image non envoyée remplacée par une plus fraîche est jetée.
  Sans client écran, le screencast est arrêté (bloc replié / fenêtre
  cachée : le front ferme le WebSocket, le flux s'arrête).
- Écran : screencast CDP Page.startScreencast, qualité automatique
  comme YouTube. Paliers 640x360 q35, 854x480 q40 (départ),
  960x540 q55, 1280x720 q70. Cible 30 img/s, minimum visé 24,
  retard visé < 100 ms. Ralentissement (img/s livrées < 24 avec
  images jetées ou accusé lent) : descente d'un palier en moins
  d'une seconde. Fluide 5 s : montée d'un palier, mais jamais moins
  de 10 s après une descente. Page immobile : le screencast CDP
  n'émet qu'au changement, donc presque aucune image. Page lente :
  la dernière image reste affichée et l'état « chargement » est
  signalé, jamais d'écran noir ou figé sans explication.
  Images en mémoire seulement, jamais écrites sur disque.
- Navigateur Playwright headless : channel chrome, puis msedge,
  puis chromium Playwright. Aucun ne démarre : erreur
  « option indisponible: <cause> », MarexGen n'installe rien.
  Profil temporaire vide effacé à l'arrêt, jamais le profil de
  l'utilisateur. Aucun déguisement (UA, stealth, proxy,
  --disable-blink-features) : le navigateur se présente tel quel.
- Sécurité : voir page_securite. Chaque requête de la page est
  interceptée (route Playwright) et revérifiée avant de passer ;
  téléchargements refusés ; mot de passe / carte jamais remplis ;
  refus du site = « REFUS_SITE: ... », un seul essai.
"""
import asyncio
import atexit
import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import signal
import struct
import sys
import tempfile
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import images_pages
import page_securite as secu
from page_filtre import FiltreReseau
from page_securite import ErreurPage

DELAI_ACTION = 20.0
DELAI_INACTIVITE = 600.0
MAX_TEXTE = 6000
MAX_SORTIE = 5300                 # SAM n'affiche souvent que 5 500 caractères
TAILLE_PARTIE = 4000
MAX_ELEMENTS = 120
PALIERS = ((640, 360, 35), (854, 480, 40), (960, 540, 55), (1280, 720, 70))
PALIER_DEPART = 1
PALIER_BATTERIE = 1                     # plafond sur batterie : 854x480
CIBLE_IMG_S = 30.0
MIN_IMG_S = 24.0
RETARD_VISE_MS = 100.0
FENETRE_DESCENTE = 0.8                  # descente décidée en < 1 s
PAUSE_IMAGE_S = 0.25                    # au-delà : page immobile
FLUIDE_MONTEE = 5.0                     # 5 s fluides avant de monter
ATTENTE_APRES_DESCENTE = 10.0
GUID_WS = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
# Lot 14d-bis : animation montrée à l'écran (seulement si un écran
# regarde). Budget total ajouté par action : ~1,5 s au plus.
ANIM_ADRESSE_S = 0.5              # laisser voir l'adresse s'écrire
ANIM_CURSEUR_MS = 400             # trajet du curseur (cliquer)
ANIM_CURSEUR_REMPLIR_MS = 350     # trajet du curseur (remplir)
ANIM_CURSEUR_CORRECTION_MS = 180  # second trajet si l'élément a bougé
ANIM_AMENER_MS = 450              # amener l'élément à l'écran (rAF)
ANIM_DESCENTE_MS = 600            # descente douce après ouvrir
ANIM_DEFILEMENT_MS = 600          # defiler en douceur (rAF)
ANIM_BUDGET_S = 1.45              # plafond ajouté par action
FRAPPE_MAX_S = 1.2                # frappe lettre par lettre, au plus
FRAPPE_CARACTERES_MAX = 60        # au-delà : la fin d'un coup
ADRESSE_MAX = 200
TYPES_CHAMP_FRAPPE = (None, "", "text", "search", "email", "url",
                      "tel", "number")


def adresse_affichee(url):
    """Adresse montrée à l'écran : domaine et chemin seulement, jamais
    les paramètres après ? ou # (un jeton dans l'adresse ne doit
    jamais partir vers l'écran), 200 caractères au plus."""
    try:
        morceaux = urllib.parse.urlsplit(str(url or ""))
    except ValueError:
        return ""
    hote = morceaux.hostname or ""
    if not hote:
        return ""
    try:
        port = morceaux.port
    except ValueError:
        port = None
    if port:
        hote = f"{hote}:{port}"
    # Un « ? » encodé (%3F) cache aussi des paramètres : coupé pareil.
    chemin = re.split(r"[?#]", urllib.parse.unquote(morceaux.path or ""))[0]
    if chemin == "/":
        chemin = ""
    texte = "".join(c for c in hote + chemin
                    if c.isprintable() and c not in "?#")
    return texte[:ADRESSE_MAX]


def nom_palier(indice):
    l, h, _q = PALIERS[indice]
    return f"{l}x{h}"


# ── régulateur de qualité (pur, testable sans navigateur) ───────────────────
class RegulateurEcran:
    """Mesure img/s livrées, images jetées, retard d'accusé ; décide
    les changements de palier. horloge injectable pour les tests."""

    def __init__(self, horloge=time.monotonic):
        self.horloge = horloge
        self.palier = PALIER_DEPART
        self.palier_max = len(PALIERS) - 1
        self.pause = False
        self.recues = 0
        self.livrees = 0
        self.jetees = 0
        self.limitees = 0               # cadence 30 img/s, pas une saturation
        self.en_chargement = False
        self._pas_descente_avant = 0.0
        self._livrees_depuis_grace = 0
        self._stats_client = None       # (instant, fps, retard_ms, jetees)
        self._livraisons = []           # instants de livraison (fenêtre)
        self._jets = []                 # instants des images jetées
        self._retards_ms = []           # accusé - envoi, derniers
        self._derniere_descente = None
        self._fluide_depuis = None
        self._cpu_debut = time.process_time()
        self._cpu_instant = horloge()

    # événements
    def image_recue(self):
        self.recues += 1

    def image_jetee(self):
        self.jetees += 1
        self._jets.append(self.horloge())

    def image_limitee(self):
        self.limitees += 1

    def suspendre_descente(self, secondes):
        """Grâce au démarrage de l'écran / changement de page : le
        débit de chauffe ne fait pas descendre le palier."""
        self._pas_descente_avant = self.horloge() + secondes
        self._fluide_depuis = None
        self._livrees_depuis_grace = 0

    def image_livree(self, retard_ms=None):
        maintenant = self.horloge()
        self.livrees += 1
        self._livrees_depuis_grace += 1
        self._livraisons.append(maintenant)
        if retard_ms is not None:
            self._retards_ms.append(retard_ms)
            self._retards_ms = self._retards_ms[-30:]
        self._purger(maintenant)

    def _purger(self, maintenant):
        limite = maintenant - max(FENETRE_DESCENTE, 1.0)
        self._livraisons = [t for t in self._livraisons if t >= limite]
        self._jets = [t for t in self._jets if t >= limite]

    def img_s(self):
        maintenant = self.horloge()
        self._purger(maintenant)
        recentes = [t for t in self._livraisons
                    if t >= maintenant - FENETRE_DESCENTE]
        return len(recentes) / FENETRE_DESCENTE

    def cadence_mouvement(self):
        """img/s PENDANT le mouvement, ou None s'il y en a trop peu. Le
        screencast n'émet qu'au changement : un silence est une page
        immobile, pas une lenteur, et ne doit pas baisser la netteté."""
        limite = self.horloge() - FENETRE_DESCENTE
        t = [i for i in self._livraisons if i >= limite]
        ecarts = [b - a for a, b in zip(t, t[1:]) if b - a <= PAUSE_IMAGE_S]
        if len(ecarts) < 4:
            return None
        return len(ecarts) / max(sum(ecarts), 1e-6)

    def retard_ms(self):
        if not self._retards_ms:
            return 0.0
        return sum(self._retards_ms) / len(self._retards_ms)

    def cpu_pourcent(self):
        # Fenêtre glissante : depuis le dernier échantillon (> 0,5 s),
        # CPU du processus service seul (pas du navigateur enfant).
        maintenant = self.horloge()
        ecoule = maintenant - self._cpu_instant
        if ecoule < 0.5:
            return getattr(self, "_cpu_dernier", 0.0)
        cpu = time.process_time() - self._cpu_debut
        self._cpu_debut = time.process_time()
        self._cpu_instant = maintenant
        self._cpu_dernier = round(100.0 * cpu / ecoule, 1)
        return self._cpu_dernier

    def stats_client(self, fps, retard_ms, jetees):
        """Mesures du front (fenêtre ~2 s) : fps reçues, retard
        réception -> dessin, images jetées chez lui."""
        try:
            self._stats_client = (self.horloge(), float(fps),
                                  float(retard_ms), int(jetees))
        except (TypeError, ValueError):
            pass

    def fixer_palier_max(self, valeur):
        """valeur : indice 0..3 ou « 854x480 ». Rend le palier courant
        si un changement immédiat s'impose, sinon None."""
        if valeur is None:               # aucun plafond (front secteur)
            self.palier_max = len(PALIERS) - 1
            return None
        indice = None
        if isinstance(valeur, int) and 0 <= valeur < len(PALIERS):
            indice = valeur
        else:
            for i in range(len(PALIERS)):
                if str(valeur).strip() == nom_palier(i):
                    indice = i
        if indice is None:
            return None
        self.palier_max = indice
        if self.palier > indice:
            self.palier = indice
            self._derniere_descente = self.horloge()
            return self.palier
        return None

    def evaluer(self):
        """À appeler régulièrement (et à chaque livraison). Rend le
        nouveau palier si changement, sinon None."""
        if self.pause:
            return None
        maintenant = self.horloge()
        debit = self.img_s()
        jets_recents = len([t for t in self._jets
                            if t >= maintenant - FENETRE_DESCENTE])
        retard = self.retard_ms()
        # Ralentissement = débit en mouvement sous le minimum (24),
        # que la cause soit le PC chargé, le réseau ou l'affichage :
        # descendre d'un palier soulage les trois. Page presque
        # immobile (débit < 5) : on garde la qualité, sauf saturation
        # franche (images jetées faute d'accusé, accusé lent).
        sature = jets_recents >= 3 or retard > RETARD_VISE_MS
        debit_efficace = debit
        if self._stats_client is not None:
            instant, fps_client, retard_client, jetees_client = \
                self._stats_client
            if maintenant - instant < 4:
                # Le front voit le débit réel d'affichage : il compte.
                if 0 < fps_client < debit_efficace:
                    debit_efficace = fps_client
                if retard_client > RETARD_VISE_MS or jetees_client >= 3:
                    sature = True
        cadence = self.cadence_mouvement()
        lent = cadence is not None and cadence < MIN_IMG_S
        if ((lent or (sature and debit_efficace < MIN_IMG_S))
                and self.palier > 0 and not self.en_chargement
                and self._livrees_depuis_grace >= 20
                and maintenant >= self._pas_descente_avant):
            # Pas de descente en rafale : une par fenêtre d'évaluation.
            if (self._derniere_descente is None
                    or maintenant - self._derniere_descente >= FENETRE_DESCENTE):
                self.palier -= 1
                self._derniere_descente = maintenant
                self._fluide_depuis = None
                self._jets.clear()
                self._retards_ms.clear()
                return self.palier
            return None
        fluide = (debit_efficace >= CIBLE_IMG_S - 2 and jets_recents == 0
                  and retard <= RETARD_VISE_MS)
        if not fluide:
            self._fluide_depuis = None
            return None
        if self._fluide_depuis is None:
            self._fluide_depuis = maintenant
            return None
        if maintenant - self._fluide_depuis < FLUIDE_MONTEE:
            return None
        if (self._derniere_descente is not None
                and maintenant - self._derniere_descente
                < ATTENTE_APRES_DESCENTE):
            return None
        if self.palier >= min(self.palier_max, len(PALIERS) - 1):
            return None
        self.palier += 1
        self._fluide_depuis = maintenant
        return self.palier

    def stats(self):
        return {"palier": nom_palier(self.palier),
                "img_s": round(self.img_s(), 1),
                "retard_ms": round(self.retard_ms(), 1),
                "recues": self.recues, "livrees": self.livrees,
                "jetees": self.jetees, "limitees": self.limitees,
                "cpu_pourcent": self.cpu_pourcent()}


# ── formatage du texte rendu à SAM (6000 caractères maximum) ────────────────
def _ligne_element(el):
    libelle = " ".join(str(el.get("libelle") or "").split())[:80]
    genre = el.get("genre") or "élément"
    ligne = f"[{el['n']}] {genre} : {libelle or '(sans texte)'}"
    if el.get("href"):
        # Une adresse coupée en silence serait ouverte ou citée telle quelle.
        href = str(el["href"])
        ligne += f" -> {href}" if len(href) <= 200 \
            else f" -> {href[:100]}… (adresse coupée : cliquer)"
    return ligne


def decouper_texte(texte):
    """Parties de TAILLE_PARTIE caractères au plus, coupées entre deux mots."""
    texte = " ".join(str(texte or "").split())
    parties = []
    while len(texte) > TAILLE_PARTIE:
        coupe = texte.rfind(" ", TAILLE_PARTIE // 2, TAILLE_PARTIE)
        coupe = coupe if coupe > 0 else TAILLE_PARTIE
        parties.append(texte[:coupe])
        texte = texte[coupe:].lstrip()
    return parties + [texte] if texte or not parties else parties


FIN_TEXTE_LU = "(fin du texte lu)"


def formater_page(page, prefixe="", partie=0):
    """page : {titre, url, texte, elements}. Le TEXTE passe d'abord ; les
    éléments (champs, puis boutons, puis liens) prennent la place qui reste :
    le menu d'un site ne doit jamais cacher son contenu."""
    entete = prefixe.rstrip() + "\n" if prefixe else ""
    entete += f"Titre : {str(page.get('titre') or '(sans titre)')[:200]}\n"
    entete += f"Adresse : {str(page.get('url') or '')[:300]}\n"
    parties = decouper_texte(page.get("texte"))
    partie = max(0, min(partie, len(parties) - 1))
    texte = entete
    if parties[partie]:
        texte += f"Texte, partie {partie + 1} sur {len(parties)} :\n{parties[partie]}\n"
        if partie + 1 < len(parties):
            texte += "(suite du texte : page.py defiler)\n"
        # Lot 19-57 : ce qui suit dans la même sortie n'est plus la page.
        texte += FIN_TEXTE_LU + "\n"
    rang = {"champ": 0, "liste": 0, "bouton": 1}
    elements = sorted((e for e in page.get("elements") or [] if e.get("libelle") or e.get("genre") == "champ"),
                      key=lambda e: rang.get(e.get("genre"), 2))
    lignes, reste = [], MAX_SORTIE - len(texte) - 130
    for e in elements:
        ligne = _ligne_element(e)
        if len(lignes) >= 25 or reste < len(ligne) + 1:
            break
        lignes.append(ligne)
        reste -= len(ligne) + 1
    if lignes:
        texte += "\nÉléments cliquables ou à remplir :\n" + "\n".join(lignes)
        if len(lignes) < len(elements):
            texte += f"\n(+ {len(elements) - len(lignes)} autres : page.py liens, ou cliquer \"<texte>\")"
    return texte[:MAX_TEXTE]


def formater_liens(page):
    liens = [e for e in (page.get("elements") or []) if e.get("href")]
    if not liens:
        return "Aucun lien sur cette page."
    texte = "Liens de la page :\n" + "\n".join(_ligne_element(e)
                                               for e in liens)
    return texte[:MAX_TEXTE]


# ── navigateur Playwright (adaptateur réel) ─────────────────────────────────
_JS_EXTRACTION = r"""
() => {
  const visibles = el => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden'
        && s.display !== 'none';
  };
  const selecteur = 'a[href], button, input, select, textarea, '
                   + '[role="button"], [role="link"]';
  const elements = [];
  let n = 0;
  for (const el of document.querySelectorAll(selecteur)) {
    if (!visibles(el)) continue;
    const type = (el.getAttribute('type') || '').toLowerCase();
    if (type === 'hidden') continue;
    n += 1;
    if (n > 120) break;
    el.setAttribute('data-marexgen-n', String(n));
    const libelle = (el.innerText || el.value || el.placeholder
      || el.getAttribute('aria-label') || el.getAttribute('name')
      || el.getAttribute('title') || '').trim();
    let genre = 'élément';
    if (el.tagName === 'A') genre = 'lien';
    else if (el.tagName === 'BUTTON' || el.getAttribute('role') === 'button')
      genre = 'bouton';
    else if (el.tagName === 'SELECT') genre = 'liste';
    else if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT')
      genre = 'champ';
    elements.push({n, genre, libelle: libelle.slice(0, 120),
      href: el.href || null, type: type || null,
      autocomplete: el.getAttribute('autocomplete') || null,
      nom: el.getAttribute('name') || null});
  }
  // Contenu principal seulement, s'il est assez long : pas les menus.
  const articles = document.querySelectorAll('article');
  const zone = [document.querySelector('main, [role="main"]'),
                articles.length === 1 ? articles[0] : null]
    .find(z => z && (z.innerText || '').trim().length > 600) || document.body;
  // Lot 19-57 : les balises qui portent la photo du produit, lues
  // dans la page déjà ouverte (jamais rouverte pour cela).
  const meta = selecteur => {
    const el = document.querySelector(selecteur);
    return el ? (el.getAttribute('content') || '').slice(0, 2000) : '';
  };
  const balises = {
    jsonld: [...document.querySelectorAll(
        'script[type="application/ld+json"]')]
      .slice(0, 8).map(s => (s.textContent || '').slice(0, 60000)),
    og: meta('meta[property="og:image"]'),
    twitter: meta('meta[name="twitter:image"]'),
  };
  return {titre: document.title || '', url: location.href,
          texte: ((zone ? zone.innerText : '') || '').slice(0, 300000),
          elements, balises};
}
"""


# Animation dans la page (lot 14d-bis) : défilement en
# requestAnimationFrame, jamais de petits sauts depuis Python, et
# jamais de curseur/cercle ajouté dans la page du site (dessinés par
# l'appli). window.__marexgenAnimStop coupe l'animation (Arrêter).
_JS_DEFILEMENT = r"""
const __defilerVers = async (x, y, ms) => {
  const x0 = scrollX, y0 = scrollY, dx = x - x0, dy = y - y0;
  if (!dx && !dy) return;
  window.__marexgenAnimStop = false;
  const ease = t => t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
  const debut = performance.now();
  await new Promise(resolve => {
    const pas = maintenant => {
      if (window.__marexgenAnimStop) return resolve();
      const t = Math.min(1, (maintenant - debut) / ms);
      scrollTo(x0 + dx * ease(t), y0 + dy * ease(t));
      if (t < 1) requestAnimationFrame(pas); else resolve();
    };
    requestAnimationFrame(pas);
  });
};
"""

_JS_POSITION = r"""
(n) => {
  const el = document.querySelector(`[data-marexgen-n="${n}"]`);
  if (!el || !el.isConnected) return null;
  const r = el.getBoundingClientRect();
  if (r.width <= 0 || r.height <= 0) return null;
  return {x: (r.left + r.width / 2) / innerWidth,
          y: (r.top + r.height / 2) / innerHeight};
}
"""

_JS_AMENER = r"""
async ({n, ms}) => {
""" + _JS_DEFILEMENT + r"""
  window.__marexgenAnimStop = false;
  const el = document.querySelector(`[data-marexgen-n="${n}"]`);
  if (!el || !el.isConnected) return null;
  const centre = () => {
    const r = el.getBoundingClientRect();
    return {r, x: (r.left + r.width / 2) / innerWidth,
            y: (r.top + r.height / 2) / innerHeight};
  };
  const centreVisible = c => c.x >= 0 && c.x <= 1 && c.y >= 0 && c.y <= 1;
  let c = centre();
  if (!centreVisible(c)) {
    await __defilerVers(scrollX + c.r.left + c.r.width / 2 - innerWidth / 2,
                        scrollY + c.r.top + c.r.height / 2 - innerHeight / 2,
                        ms);
    if (!el.isConnected) return null;
    c = centre();
    if (!centreVisible(c)) {
      // Conteneur défilant interne : le défilement de la fenêtre ne
      // suffit pas, scrollIntoView doux prend le relais.
      el.scrollIntoView({block: 'center', inline: 'center',
                         behavior: 'smooth'});
      let dernier = null, stable = 0;
      const debut = performance.now();
      while (performance.now() - debut < 400
             && !window.__marexgenAnimStop) {
        await new Promise(r => requestAnimationFrame(r));
        if (!el.isConnected) return null;
        const r = el.getBoundingClientRect();
        const cle = r.left + ',' + r.top;
        if (cle === dernier) { if (++stable >= 3) break; }
        else { stable = 0; dernier = cle; }
      }
      c = centre();
    }
  }
  if (!el.isConnected) return null;
  return {x: c.x, y: c.y};
}
"""

# Champ de recherche du site et son bouton, repérés à chaque appel :
# beaucoup de sites remplacent le champ dès qu'on clique dedans.
CHAMP_RECHERCHE, BOUTON_RECHERCHE = 9001, 9002
_JS_RECHERCHE = r"""
([champN, boutonN]) => {
  const visible = el => {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 20 && r.height > 8 && s.visibility !== 'hidden'
        && s.display !== 'none' && !el.disabled && !el.readOnly;
  };
  for (const n of [champN, boutonN])
    document.querySelectorAll(`[data-marexgen-n="${n}"]`)
      .forEach(e => e.removeAttribute('data-marexgen-n'));
  const mots = /recherch|search|cherch/i;
  const note = el => {
    const type = (el.getAttribute('type') || 'text').toLowerCase();
    if (el.tagName === 'INPUT' && !['text', 'search'].includes(type)) return 0;
    const nom = el.getAttribute('name') || '';
    const dit = [nom, el.id, el.placeholder, el.getAttribute('aria-label'),
                 el.getAttribute('title')].join(' ');
    return (type === 'search' || el.getAttribute('role') === 'searchbox' ? 4 : 0)
         + (mots.test(dit) ? 3 : 0)
         + (/^(q|s|k|query|keyword|keywords|field-keywords)$/i.test(nom) ? 3 : 0)
         + (el.closest('[role="search"], form[action*="search" i], form[action*="recherche" i]') ? 2 : 0);
  };
  let champ = null, meilleur = 0;
  for (const el of document.querySelectorAll('input, textarea')) {
    const points = visible(el) ? note(el) : 0;
    if (points > meilleur) { champ = el; meilleur = points; }
  }
  if (!champ || meilleur < 3) return null;
  champ.setAttribute('data-marexgen-n', String(champN));
  const cadre = champ.form || champ.closest('[role="search"]');
  const bouton = cadre && [...cadre.querySelectorAll(
      'button[type="submit"], input[type="submit"], input[type="image"], button:not([type])')]
    .find(visible);
  if (bouton) bouton.setAttribute('data-marexgen-n', String(boutonN));
  return {valeur: champ.value, bouton: !!bouton,
          type: champ.getAttribute('type'), nom: champ.getAttribute('name'),
          autocomplete: champ.getAttribute('autocomplete'),
          libelle: champ.placeholder || champ.getAttribute('aria-label') || ''};
}
"""

_JS_DESCENTE = r"""
async ({fraction, ms}) => {
""" + _JS_DEFILEMENT + r"""
  const maxY = Math.max(0, document.documentElement.scrollHeight
                           - innerHeight);
  const cible = Math.min(scrollY + innerHeight * fraction, maxY);
  await __defilerVers(scrollX, cible, ms);
  return scrollY;
}
"""


async def _lancer_contexte(playwright, profil, executable_test=None,
                           arguments_test=None, port_filtre=0):
    """chrome -> msedge -> chromium Playwright. Rend (contexte, canal).
    executable_test / arguments_test : injection de test uniquement."""
    essais = []
    if executable_test:
        essais.append(("test", {"executable_path": executable_test}))
    else:
        essais.append(("chrome", {"channel": "chrome"}))
        essais.append(("msedge", {"channel": "msedge"}))
        essais.append(("chromium", {}))
    causes = []
    for canal, options in essais:
        try:
            contexte = await playwright.chromium.launch_persistent_context(
                profil, headless=True, accept_downloads=False,
                viewport={"width": 1280, "height": 720},
                timeout=8000, service_workers="block",
                # « <-loopback> » : les adresses locales passent aussi par
                # le filtre. WebRTC : pas d'UDP direct hors du filtre.
                proxy={"server": f"http://127.0.0.1:{port_filtre}",
                       "bypass": "<-loopback>"},
                args=["--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                      *(arguments_test or [])], **options)
            return contexte, canal
        except Exception as exc:                       # canal absent, etc.
            causes.append(f"{canal} : {str(exc).splitlines()[0][:160]}")
    raise ErreurPage(secu.PREFIXE_INDISPONIBLE
                     + "aucun navigateur démarre (" + " ; ".join(causes) + ")")


class NavigateurPlaywright:
    """Adaptateur réel. Interface utilisée par ServicePage :
    ouvrir(url)->statut, instantane(), cliquer(n), remplir(n, texte),
    defiler(), retour()->bool, clic(x, y), annuler(), fermer(),
    demarrer_ecran(rappel), changer_palier(i), arreter_ecran(),
    dernier_statut, en_chargement, url_actuelle().
    Animation écran (lot 14d-bis, optionnelle pour les faux
    navigateurs de test) : position_element(n, amener)->(x, y)|None,
    descente_douce(), defiler_doux(), taper(n, texte, budget_s)."""

    def __init__(self, resolveur=None, autoriser_local_test=False,
                 executable_test=None, arguments_test=None,
                 playwright_factory=None):
        self.resolveur = resolveur
        self.autoriser_local_test = autoriser_local_test
        self.executable_test = executable_test
        self.arguments_test = arguments_test
        self._playwright_factory = playwright_factory
        self._pw = None
        self._contexte = None
        self._page = None
        self._profil = None
        self._cdp = None
        self._rappel_image = None
        self._palier_ecran = None
        self.dernier_statut = None
        self.en_chargement = False
        self.dernier_blocage = None
        self.pid_navigateur = None
        self.canal = None
        self._cache_dns = {}
        self._filtre = None

    # -- démarrage / arrêt
    async def _demarrer(self):
        if self._contexte is not None:
            return
        try:
            if self._playwright_factory is not None:
                self._pw = await self._playwright_factory()
            else:
                from playwright.async_api import async_playwright
                self._pw = await async_playwright().start()
        except Exception as exc:
            raise ErreurPage(secu.PREFIXE_INDISPONIBLE
                             + f"Playwright indisponible ({exc})")
        self._profil = tempfile.mkdtemp(prefix="marexgen-page-")
        self._filtre = FiltreReseau(self.resolveur, self.autoriser_local_test,
                                    self._noter_blocage)
        try:
            await self._filtre.demarrer()
            self._contexte, self.canal = await _lancer_contexte(
                self._pw, self._profil, self.executable_test,
                self.arguments_test, self._filtre.port)
        except BaseException:
            await self._filtre.arreter()
            shutil.rmtree(self._profil, ignore_errors=True)
            self._profil = None
            await self._arreter_pw()
            raise
        await self._contexte.route("**/*", self._intercepter)
        self._contexte.on("page", self._nouvelle_page)
        pages = self._contexte.pages
        self._page = pages[0] if pages else await self._contexte.new_page()
        self._brancher_page(self._page)
        await self._pid_via_cdp()

    def _noter_blocage(self, url):
        self.dernier_blocage = url

    async def _arreter_pw(self):
        if self._pw is not None:
            try:
                await self._pw.stop()
            except Exception:
                pass
            self._pw = None

    async def _pid_via_cdp(self):
        try:
            navigateur = getattr(self._contexte, "browser", None)
            if navigateur is not None:
                session = await navigateur.new_browser_cdp_session()
            else:
                session = await self._contexte.new_cdp_session(self._page)
            infos = await session.send("SystemInfo.getProcessInfo")
            for proc in infos.get("processInfo", []):
                if proc.get("type") == "browser":
                    self.pid_navigateur = proc.get("id")
            await session.detach()
        except Exception:
            self.pid_navigateur = None

    def _brancher_page(self, page):
        page.on("download", self._refuser_telechargement)
        page.on("response", self._sur_reponse)
        page.on("framenavigated", self._sur_navigation)
        page.on("load", self._sur_chargement_fini)

    def _nouvelle_page(self, page):
        # Une seule page suivie : la nouvelle (lien _blank, popup)
        # devient la page courante, l'ancienne est fermée.
        ancienne = self._page
        self._page = page
        self._brancher_page(page)
        self.dernier_statut = None
        self.en_chargement = True
        if ancienne is not None and ancienne is not page:
            asyncio.ensure_future(self._fermer_sans_bruit(ancienne))
        if self._rappel_image is not None:
            asyncio.ensure_future(self._redemarrer_ecran())

    @staticmethod
    async def _fermer_sans_bruit(page):
        try:
            await page.close()
        except Exception:
            pass

    @staticmethod
    def _refuser_telechargement(telechargement):
        asyncio.ensure_future(
            NavigateurPlaywright._annuler_telechargement(telechargement))

    @staticmethod
    async def _annuler_telechargement(telechargement):
        try:
            await telechargement.cancel()
        except Exception:
            pass
        try:
            await telechargement.delete()
        except Exception:
            pass

    def _sur_reponse(self, reponse):
        try:
            if reponse.request.is_navigation_request() and \
                    reponse.frame == self._page.main_frame:
                self.dernier_statut = reponse.status
        except Exception:
            pass

    def _sur_navigation(self, frame):
        try:
            if frame == self._page.main_frame:
                self.en_chargement = True
        except Exception:
            pass

    def _sur_chargement_fini(self, _page=None):
        self.en_chargement = False

    async def fermer(self):
        rappel, self._rappel_image = self._rappel_image, None
        try:
            await self.arreter_ecran()
        except Exception:
            pass
        if self._contexte is not None:
            try:
                await self._contexte.close()
            except Exception:
                pass
            self._contexte = None
            self._page = None
        if self._filtre is not None:
            await self._filtre.arreter()
            self._filtre = None
        await self._arreter_pw()
        if self._profil:
            shutil.rmtree(self._profil, ignore_errors=True)
            self._profil = None
        self.pid_navigateur = None

    # -- interception de chaque requête
    async def _intercepter(self, route):
        url = route.request.url
        scheme = urllib.parse.urlsplit(url).scheme.lower()
        if scheme in ("data", "blob", "about"):
            await route.continue_()
            return
        if scheme not in ("http", "https"):
            self.dernier_blocage = url
            await route.abort("blockedbyclient")
            return
        hote = urllib.parse.urlsplit(url).hostname or ""
        maintenant = time.monotonic()
        en_cache = self._cache_dns.get(hote)
        if en_cache and maintenant - en_cache[0] < 30:
            autorise = en_cache[1]
        else:
            boucle = asyncio.get_running_loop()
            autorise = await boucle.run_in_executor(
                None, secu.url_ressource_autorisee, url, self.resolveur,
                self.autoriser_local_test)
            self._cache_dns[hote] = (maintenant, autorise)
        if autorise:
            await route.continue_()
        else:
            self.dernier_blocage = url
            await route.abort("blockedbyclient")

    # -- actions
    def url_actuelle(self):
        return self._page.url if self._page is not None else ""

    async def ouvrir(self, url):
        await self._demarrer()
        self.dernier_blocage = None
        self.dernier_statut = None
        self.en_chargement = True
        try:
            reponse = await self._page.goto(
                url, wait_until="domcontentloaded", timeout=15000)
        except Exception as exc:
            self.en_chargement = False
            raise self._traduire_erreur(exc)
        self.en_chargement = False
        if reponse is not None:
            self.dernier_statut = reponse.status
        return self.dernier_statut

    def _traduire_erreur(self, exc):
        message = str(exc)
        if self.dernier_blocage:
            hote = urllib.parse.urlsplit(self.dernier_blocage).hostname
            return ErreurPage(
                f"Adresse locale ou privée refusée : {hote}.")
        if "ERR_BLOCKED_BY_CLIENT" in message:
            return ErreurPage(
                "Adresse locale ou privée refusée (redirection ou "
                "ressource bloquée).")
        if "ERR_NAME_NOT_RESOLVED" in message:
            return ErreurPage("Site introuvable : le nom ne répond pas.")
        if "Timeout" in message or "timeout" in message:
            return ErreurPage("Le site met trop de temps à répondre.")
        # Jamais de paramètres d'adresse (jeton éventuel) dans le
        # message rendu ni dans un journal.
        propre = message.splitlines()[0]
        for separateur in ("?", "#"):
            propre = propre.split(separateur)[0]
        return ErreurPage("La page n'a pas pu s'ouvrir : "
                          + propre[:200])

    async def instantane(self):
        if self._page is None:
            raise ErreurPage("Aucune page ouverte.")
        try:
            return await self._page.evaluate(_JS_EXTRACTION)
        except Exception as exc:
            raise ErreurPage("Lecture de la page impossible : "
                             + str(exc).splitlines()[0][:200])

    async def _attendre(self):
        try:
            await self._page.wait_for_load_state(
                "domcontentloaded", timeout=8000)
        except Exception:
            pass
        self.en_chargement = False

    async def cliquer(self, numero):
        self.dernier_blocage = None
        self.en_chargement = True
        try:
            await self._page.click(f'[data-marexgen-n="{numero}"]',
                                   timeout=8000)
        except Exception as exc:
            self.en_chargement = False
            if self.dernier_blocage:
                raise self._traduire_erreur(exc)
            raise ErreurPage(
                f"Élément [{numero}] introuvable ou non cliquable : "
                "relis la page puis réessaie.")
        await self._attendre()

    async def remplir(self, numero, texte):
        try:
            await self._page.fill(f'[data-marexgen-n="{numero}"]',
                                  texte, timeout=8000)
        except Exception:
            raise ErreurPage(
                f"Champ [{numero}] introuvable ou non remplissable : "
                "relis la page puis réessaie.")

    async def defiler(self):
        await self._page.evaluate(
            "() => window.scrollBy(0, Math.floor(window.innerHeight * 0.9))")
        await asyncio.sleep(0.3)

    # -- animation montrée à l'écran (lot 14d-bis)
    async def position_element(self, numero, amener=False):
        """Centre réel de l'élément, normalisé 0..1, ou None si
        l'élément a disparu (page remplacée pendant le trajet).
        amener=True : défilement doux (rAF) pour le mettre à l'écran
        d'abord. Ne lève jamais (hors annulation) : l'animation ne
        doit pas faire échouer l'action."""
        if self._page is None:
            return None
        try:
            if amener:
                resultat = await asyncio.wait_for(
                    self._page.evaluate(
                        _JS_AMENER, {"n": numero, "ms": ANIM_AMENER_MS}),
                    timeout=ANIM_AMENER_MS / 1000 + 0.8)
            else:
                resultat = await asyncio.wait_for(
                    self._page.evaluate(_JS_POSITION, numero), timeout=1.0)
        except asyncio.CancelledError:
            raise
        except Exception:
            return None
        if not resultat:
            return None
        try:
            x, y = float(resultat["x"]), float(resultat["y"])
        except (KeyError, TypeError, ValueError):
            return None
        return (min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0))

    async def descente_douce(self, fraction=0.9, ms=ANIM_DESCENTE_MS):
        """Descente douce d'environ un écran, animée en rAF dans la
        page. Échec silencieux : l'action continue normalement."""
        if self._page is None:
            return
        try:
            await asyncio.wait_for(
                self._page.evaluate(
                    _JS_DESCENTE, {"fraction": fraction, "ms": ms}),
                timeout=ms / 1000 + 0.8)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass

    async def defiler_doux(self):
        await self.descente_douce(0.9, ANIM_DEFILEMENT_MS)

    async def taper(self, numero, texte, budget_s):
        """Clic réel sur le champ, champ vidé, frappe lettre par
        lettre dans le budget (au-delà de 60 caractères, la fin d'un
        coup). Valeur finale vérifiée : si elle n'est pas exactement
        celle demandée, repli sur fill. La valeur tapée ne part ni
        vers l'écran ni dans un journal."""
        selecteur = f'[data-marexgen-n="{numero}"]'
        try:
            await self._page.click(selecteur, timeout=3000)
            await self._page.fill(selecteur, "", timeout=3000)
            a_taper = texte[:FRAPPE_CARACTERES_MAX]
            reste = texte[FRAPPE_CARACTERES_MAX:]
            if a_taper:
                delai = min(0.07, budget_s / len(a_taper)) \
                    if budget_s > 0 else 0.0
                for indice, caractere in enumerate(a_taper):
                    await self._page.keyboard.insert_text(caractere)
                    if delai and indice + 1 < len(a_taper):
                        await asyncio.sleep(delai)
            if reste:
                await self._page.keyboard.insert_text(reste)
            valeur = await self._page.evaluate(
                """(n) => { const el = document.querySelector(
                       `[data-marexgen-n="${n}"]`);
                     return el ? (el.value ?? el.textContent ?? "") : ""; }""",
                numero)
            if valeur == texte:
                return
        except asyncio.CancelledError:
            raise
        except Exception:
            pass                    # repli fill ci-dessous
        await self.remplir(numero, texte)

    async def champ_recherche(self):
        return await self._page.evaluate(
            _JS_RECHERCHE, [CHAMP_RECHERCHE, BOUTON_RECHERCHE])

    async def saisir_recherche(self, texte, lent):
        """Clic, puis frappe dans le champ ACTIF : le site a pu remplacer
        celui où l'on a cliqué. Valeur relue sur le champ du moment."""
        selecteur = f'[data-marexgen-n="{CHAMP_RECHERCHE}"]'
        await self._page.click(selecteur, timeout=3000)
        await asyncio.sleep(0.3)
        champ = await self.champ_recherche()
        if champ is None:
            raise ErreurPage("Le champ de recherche a disparu.")
        await self._page.fill(selecteur, "", timeout=2000)
        await self._page.focus(selecteur, timeout=2000)
        pause = min(0.07, FRAPPE_MAX_S / max(len(texte), 1)) if lent else 0
        for caractere in texte:
            await self._page.keyboard.insert_text(caractere)
            if pause:
                await asyncio.sleep(pause)
        champ = await self.champ_recherche()
        if champ is None or champ["valeur"] != texte:
            await self._page.fill(selecteur, texte, timeout=2000)
            champ = await self.champ_recherche() or {}
        return champ

    async def lancer_recherche(self, bouton):
        """Bouton du site s'il répond, sinon touche Entrée."""
        self.dernier_blocage = None
        self.en_chargement = True
        avant = self._page.url
        try:
            for essai in (("bouton", "entree") if bouton else ("entree",)):
                try:
                    async with self._page.expect_navigation(
                            wait_until="domcontentloaded", timeout=6000):
                        if essai == "bouton":
                            await self._page.click(
                                f'[data-marexgen-n="{BOUTON_RECHERCHE}"]',
                                timeout=2000)
                        else:
                            await self._page.press(
                                f'[data-marexgen-n="{CHAMP_RECHERCHE}"]',
                                "Enter", timeout=2000)
                    return True
                except asyncio.CancelledError:
                    raise
                except Exception:
                    if self.dernier_blocage:
                        raise ErreurPage("Adresse locale ou privée refusée.")
                    if self._page.url != avant:
                        return True
            return False
        finally:
            self.en_chargement = False

    async def retour(self):
        self.dernier_blocage = None
        self.en_chargement = True
        try:
            reponse = await self._page.go_back(
                wait_until="domcontentloaded", timeout=10000)
        except Exception as exc:
            self.en_chargement = False
            raise self._traduire_erreur(exc)
        self.en_chargement = False
        if reponse is None:
            return False
        self.dernier_statut = reponse.status
        return True

    async def clic(self, x, y):
        taille = self._page.viewport_size or {"width": 1280, "height": 720}
        await self._page.mouse.click(x * taille["width"],
                                     y * taille["height"])
        await self._attendre()

    async def annuler(self):
        """Coupe le chargement en cours sans perdre la page si possible."""
        self.en_chargement = False
        if self._page is None:
            return
        try:
            await asyncio.wait_for(
                self._page.evaluate(
                    "() => { window.__marexgenAnimStop = true;"
                    " window.stop(); }"), timeout=2)
        except Exception:
            ancienne, self._page = self._page, None
            await self._fermer_sans_bruit(ancienne)
            if self._contexte is not None:
                self._page = await self._contexte.new_page()
                self._brancher_page(self._page)
                if self._rappel_image is not None:
                    await self._redemarrer_ecran()

    # -- écran (screencast CDP)
    async def demarrer_ecran(self, rappel, palier):
        await self._demarrer()
        self._rappel_image = rappel
        self._palier_ecran = palier
        await self._lancer_screencast()

    async def changer_palier(self, palier):
        if self._rappel_image is None or palier == self._palier_ecran:
            self._palier_ecran = palier
            return
        self._palier_ecran = palier
        await self._lancer_screencast()

    async def _redemarrer_ecran(self):
        self._cdp = None
        await self._lancer_screencast()

    async def _lancer_screencast(self):
        if self._page is None or self._rappel_image is None:
            return
        if self._cdp is None:
            self._cdp = await self._contexte.new_cdp_session(self._page)
            self._cdp.on("Page.screencastFrame", self._sur_image)
        largeur, hauteur, qualite = PALIERS[self._palier_ecran]
        await self._cdp.send("Page.startScreencast", {
            "format": "jpeg", "quality": qualite,
            "maxWidth": largeur, "maxHeight": hauteur,
            "everyNthFrame": 1})

    def _sur_image(self, evenement):
        # Accusé CDP immédiat, avant tout traitement.
        session_id = evenement.get("sessionId")
        if self._cdp is not None and session_id is not None:
            asyncio.ensure_future(self._accuser_cdp(session_id))
        donnees = evenement.get("data") or ""
        if donnees and self._rappel_image is not None:
            try:
                self._rappel_image(base64.b64decode(donnees))
            except Exception:
                pass

    async def _accuser_cdp(self, session_id):
        try:
            await self._cdp.send("Page.screencastFrameAck",
                                 {"sessionId": session_id})
        except Exception:
            pass

    async def arreter_ecran(self):
        self._rappel_image = None
        if self._cdp is not None:
            try:
                await self._cdp.send("Page.stopScreencast")
            except Exception:
                pass
            try:
                await self._cdp.detach()
            except Exception:
                pass
            self._cdp = None


# ── service HTTP + WebSocket (stdlib, boucle asyncio unique) ────────────────
class ClientEcran:
    def __init__(self, ecrivain):
        self.ecrivain = ecrivain
        self.derniere = None            # image en attente (la plus récente)
        self.sequence = 0
        self.sequence_envoyee = 0
        self.attend_accuse = False
        self.instant_envoi = None
        self.prochain_envoi = 0.0       # cadence cible 30 img/s
        self.envoi_programme = False
        self.verrou = asyncio.Lock()


class ServicePage:
    def __init__(self, jeton, donnees=None, navigateur=None,
                 resolveur=None, autoriser_local_test=False,
                 delai_action=DELAI_ACTION,
                 delai_inactivite=DELAI_INACTIVITE):
        self.jeton = jeton
        self.donnees = donnees or secu.dossier_donnees()
        self.resolveur = resolveur
        self.autoriser_local_test = autoriser_local_test
        self.delai_action = delai_action
        self.delai_inactivite = delai_inactivite
        self.navigateur = navigateur or NavigateurPlaywright(
            resolveur=resolveur,
            autoriser_local_test=autoriser_local_test)
        self.regulateur = RegulateurEcran()
        self.serveur = None
        self.port = None
        self.client_ecran = None
        self.tache_action = None
        self.partie_lue = 0
        self.derniere_activite = time.monotonic()
        self.en_arret = asyncio.Event()
        self._boucle = None
        self._taches = set()
        self._dernier_etat_envoye = None
        self._adresse_envoyee = None    # dernière adresse montrée

    # -- cycle de vie
    async def demarrer(self):
        self._boucle = asyncio.get_running_loop()
        self.serveur = await asyncio.start_server(
            self._sur_connexion, "127.0.0.1", 0)
        self.port = self.serveur.sockets[0].getsockname()[1]
        self._ecrire_etat()
        self._lancer_tache(self._surveiller_inactivite())
        self._lancer_tache(self._boucle_regulation())
        return self.port

    def _lancer_tache(self, coroutine):
        tache = asyncio.ensure_future(coroutine)
        self._taches.add(tache)
        tache.add_done_callback(self._taches.discard)
        return tache

    def _ecrire_etat(self):
        dossier = secu.dossier_page(self.donnees)
        os.makedirs(dossier, exist_ok=True)
        try:
            os.chmod(dossier, 0o700)
        except OSError:
            pass
        chemin = secu.chemin_etat(self.donnees)
        temporaire = f"{chemin}.{os.getpid()}.tmp"
        descripteur = os.open(temporaire,
                              os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descripteur, "w", encoding="utf-8") as fichier:
            json.dump({"port": self.port, "pid": os.getpid(),
                       "jeton": self.jeton}, fichier)
        os.replace(temporaire, chemin)
        try:
            os.chmod(chemin, 0o600)
        except OSError:
            pass

    def _effacer_etat(self):
        chemin = secu.chemin_etat(self.donnees)
        try:
            with open(chemin, encoding="utf-8") as fichier:
                etat = json.load(fichier)
            if etat.get("pid") == os.getpid():
                os.unlink(chemin)
        except (OSError, ValueError):
            pass

    async def arreter(self):
        if self.en_arret.is_set():
            return
        self.en_arret.set()
        if self.tache_action is not None and not self.tache_action.done():
            self.tache_action.cancel()
        client, self.client_ecran = self.client_ecran, None
        if client is not None:
            try:
                client.ecrivain.close()
            except Exception:
                pass
        try:
            await self.navigateur.fermer()
        except Exception:
            pass
        if self.serveur is not None:
            self.serveur.close()
            try:
                await self.serveur.wait_closed()
            except Exception:
                pass
        self._effacer_etat()
        courante = asyncio.current_task()
        for tache in list(self._taches):
            if tache is not courante and not tache.done():
                tache.cancel()

    async def _surveiller_inactivite(self):
        while not self.en_arret.is_set():
            await asyncio.sleep(1)
            if self.client_ecran is not None:
                self.derniere_activite = time.monotonic()
                continue
            if (time.monotonic() - self.derniere_activite
                    > self.delai_inactivite):
                await self.arreter()
                return

    async def _boucle_regulation(self):
        dernier_etat = 0.0
        while not self.en_arret.is_set():
            await asyncio.sleep(0.25)
            nouveau = self.regulateur.evaluer()
            if nouveau is not None and self.client_ecran is not None:
                try:
                    await self.navigateur.changer_palier(nouveau)
                except Exception:
                    pass
                await self._envoyer_etat(force=True)
                dernier_etat = time.monotonic()
            elif self.client_ecran is not None:
                # État borné chaque seconde (img/s, retard, palier) :
                # le front affiche chargement / qualité sans deviner.
                if time.monotonic() - dernier_etat >= 1.0:
                    await self._envoyer_etat(force=True)
                    dernier_etat = time.monotonic()
                else:
                    await self._envoyer_etat()

    # -- HTTP
    async def _sur_connexion(self, lecteur, ecrivain):
        try:
            entetes_brutes = await asyncio.wait_for(
                lecteur.readuntil(b"\r\n\r\n"), timeout=10)
        except Exception:
            ecrivain.close()
            return
        try:
            lignes = entetes_brutes.decode("iso-8859-1").split("\r\n")
            methode, cible, _version = lignes[0].split(" ", 2)
            entetes = {}
            for ligne in lignes[1:]:
                if ":" in ligne:
                    cle, valeur = ligne.split(":", 1)
                    entetes[cle.strip().lower()] = valeur.strip()
        except Exception:
            await self._repondre_json(ecrivain, 400,
                                      {"ok": False, "texte": "Requête illisible."})
            return
        morceaux = urllib.parse.urlsplit(cible)
        if methode == "POST" and morceaux.path == "/action":
            await self._sur_action(lecteur, ecrivain, entetes)
        elif methode == "GET" and morceaux.path == "/ecran":
            await self._sur_ecran(lecteur, ecrivain, entetes, morceaux)
        else:
            await self._repondre_json(ecrivain, 404,
                                      {"ok": False, "texte": "Chemin inconnu."})

    async def _repondre_json(self, ecrivain, code, donnees):
        corps = json.dumps(donnees, ensure_ascii=False).encode("utf-8")
        reponse = (f"HTTP/1.1 {code} X\r\nContent-Type: application/json; "
                   f"charset=utf-8\r\nContent-Length: {len(corps)}\r\n"
                   "Connection: close\r\n\r\n").encode("iso-8859-1") + corps
        try:
            ecrivain.write(reponse)
            await ecrivain.drain()
        except Exception:
            pass
        finally:
            ecrivain.close()

    def _jeton_ok(self, fourni):
        return bool(fourni) and hmac.compare_digest(
            str(fourni), self.jeton)

    async def _sur_action(self, lecteur, ecrivain, entetes):
        if not self._jeton_ok(entetes.get("x-jeton")):
            await self._repondre_json(ecrivain, 403,
                                      {"ok": False, "texte": "Jeton refusé."})
            return
        try:
            longueur = min(int(entetes.get("content-length") or 0), 65536)
            corps = await asyncio.wait_for(lecteur.readexactly(longueur),
                                           timeout=10) if longueur else b"{}"
            demande = json.loads(corps.decode("utf-8"))
            if not isinstance(demande, dict):
                raise ValueError
        except Exception:
            await self._repondre_json(
                ecrivain, 400, {"ok": False, "texte": "Demande illisible."})
            return
        self.derniere_activite = time.monotonic()
        action = str(demande.get("action") or "")
        if action == "stop":
            resultat = await self._action_stop()
            await self._repondre_json(ecrivain, 200, resultat)
            return
        if action == "fermer":
            await self._repondre_json(
                ecrivain, 200, {"ok": True, "texte": "Page fermée."})
            self._lancer_tache(self._fermer_apres_reponse())
            return
        if action == "etat":
            await self._repondre_json(ecrivain, 200, self._etat())
            return
        if self.tache_action is not None and not self.tache_action.done():
            await self._repondre_json(ecrivain, 200, {
                "ok": False,
                "texte": "Une action est déjà en cours ; arrête-la "
                         "(stop) avant d'en lancer une autre."})
            return
        self.tache_action = asyncio.ensure_future(
            self._executer(action, demande))
        try:
            resultat = await asyncio.wait_for(
                asyncio.shield(self.tache_action),
                timeout=self.delai_action + 5)
        except asyncio.TimeoutError:
            resultat = {"ok": False,
                        "texte": "Action trop longue, arrêtée."}
        except asyncio.CancelledError:
            resultat = {"ok": False, "texte": "Action arrêtée."}
        await self._repondre_json(ecrivain, 200, resultat)

    async def _fermer_apres_reponse(self):
        await asyncio.sleep(0.05)
        await self.arreter()

    async def _action_stop(self):
        tache = self.tache_action
        if tache is None or tache.done():
            return {"ok": True, "texte": "Aucune action en cours."}
        tache.cancel()
        try:
            await asyncio.wait_for(self.navigateur.annuler(), timeout=3)
        except Exception:
            pass
        return {"ok": True, "texte": "Action arrêtée."}

    def _etat(self):
        return {"ok": True, "texte": "Service page actif.",
                "url": self.navigateur.url_actuelle(),
                "chargement": bool(getattr(self.navigateur,
                                           "en_chargement", False)),
                "ecran": self.regulateur.stats()}

    async def _executer(self, action, demande):
        try:
            texte, page = await asyncio.wait_for(
                self._faire(action, demande), timeout=self.delai_action)
        except asyncio.TimeoutError:
            try:
                await asyncio.wait_for(self.navigateur.annuler(), timeout=3)
            except Exception:
                pass
            return {"ok": False,
                    "texte": f"Action trop longue ({int(self.delai_action)} s), "
                             "arrêtée. La page reste ouverte."}
        except asyncio.CancelledError:
            raise
        except ErreurPage as exc:
            return {"ok": False, "texte": str(exc),
                    "url": self.navigateur.url_actuelle(),
                    "ecran": self.regulateur.stats()}
        except Exception as exc:                       # jamais de trace à SAM
            return {"ok": False,
                    "texte": "Échec : " + str(exc).splitlines()[0][:200],
                    "url": self.navigateur.url_actuelle()}
        resultat = {"ok": True, "texte": texte,
                    "url": (page or {}).get("url")
                    or self.navigateur.url_actuelle(),
                    "titre": (page or {}).get("titre"),
                    "elements": (page or {}).get("elements") or [],
                    "ecran": self.regulateur.stats()}
        return resultat

    async def _verifier_refus(self, page):
        cause = secu.refus_site(
            getattr(self.navigateur, "dernier_statut", None),
            page.get("titre"), page.get("texte"))
        if cause:
            raise ErreurPage(
                secu.PREFIXE_REFUS_SITE + cause
                + ". Un seul essai fait ; utilise browse pour cette page.")

    async def _lire_page(self, prefixe="", suite=False):
        page = await self.navigateur.instantane()
        await self._verifier_refus(page)
        # Lot 19-57 : la photo de la page, depuis les balises de
        # l'instantané (page déjà ouverte). Hors boucle (la
        # validation peut résoudre un nom), et une panne ici ne gêne
        # jamais la lecture.
        try:
            boucle = asyncio.get_running_loop()
            await boucle.run_in_executor(
                None, lambda: images_pages.noter_page(
                    page.get("url"), balises=page.get("balises") or {},
                    donnees=self.donnees, resolveur=self.resolveur))
        except Exception:
            pass
        # « defiler » donne la partie suivante ; toute autre lecture repart
        # du début.
        derniere = len(decouper_texte(page.get("texte"))) - 1
        fini = suite and self.partie_lue >= derniere
        self.partie_lue = min(self.partie_lue + 1, derniere) if suite else 0
        if fini:
            prefixe = "Fin de la page : dernière partie du texte."
        return formater_page(page, prefixe, self.partie_lue), page

    # -- animation montrée à l'écran (lot 14d-bis)
    def _ecran_present(self):
        return self.client_ecran is not None

    async def _envoyer_adresse(self, url):
        """Adresse (domaine + chemin, sans paramètres) vers l'écran,
        seulement si elle change. Sans écran : rien. Rend True si un
        message est parti."""
        if not self._ecran_present():
            return False
        affichee = adresse_affichee(url)
        if not affichee or affichee == self._adresse_envoyee:
            return False
        self._adresse_envoyee = affichee
        await self._envoyer_texte_ecran(
            {"type": "adresse", "url": affichee})
        return True

    async def _trajet_curseur(self, numero, ms, debut):
        """Amène l'élément à l'écran en douceur, envoie le curseur
        (point d'arrivée + durée seulement), attend la fin du trajet,
        recalcule la position juste avant le clic. Rend le point
        recalculé, ou None si l'animation est impossible (élément
        disparu, page remplacée, écran parti) : l'action continue
        alors normalement. Annulation (Arrêter) propagée."""
        position = getattr(self.navigateur, "position_element", None)
        if position is None or not self._ecran_present():
            return None
        try:
            point = await position(numero, amener=True)
        except asyncio.CancelledError:
            raise
        except Exception:
            return None
        if point is None or not self._ecran_present():
            return None
        await self._envoyer_texte_ecran(
            {"type": "curseur", "x": point[0], "y": point[1], "ms": ms})
        await asyncio.sleep(ms / 1000)
        for _ in range(2):
            if not self._ecran_present():
                return point
            try:
                nouveau = await position(numero, amener=False)
            except asyncio.CancelledError:
                raise
            except Exception:
                return point
            if nouveau is None:
                return None         # page remplacée pendant le trajet
            ecart = ((nouveau[0] - point[0]) ** 2
                     + (nouveau[1] - point[1]) ** 2) ** 0.5
            point = nouveau
            if ecart <= 0.005:      # ~5 px : le curseur y est déjà
                break
            if time.monotonic() - debut > ANIM_BUDGET_S - 0.3:
                break               # budget : clic au point recalculé
            # L'élément a bougé : petit trajet de correction.
            await self._envoyer_texte_ecran(
                {"type": "curseur", "x": point[0], "y": point[1],
                 "ms": ANIM_CURSEUR_CORRECTION_MS})
            await asyncio.sleep(ANIM_CURSEUR_CORRECTION_MS / 1000)
        return point

    async def _rechercher(self, texte):
        """Recherche montrée de bout en bout : champ, frappe, bouton."""
        nav = self.navigateur
        if not texte or len(texte) > 200 or any(ord(c) < 32 for c in texte):
            raise ErreurPage("Mots de recherche vides ou illisibles.")
        await self._verifier_refus(await nav.instantane())
        champ = await nav.champ_recherche()
        if champ is None:
            raise ErreurPage("Pas de champ de recherche visible sur cette page.")
        if secu.champ_sensible(champ.get("type"), champ.get("autocomplete"),
                               champ.get("nom"), champ.get("libelle")):
            raise ErreurPage("Champ refusé : mot de passe ou carte bancaire.")

        async def montrer(numero, ms):
            point = await self._trajet_curseur(numero, ms, time.monotonic())
            if point is not None:
                await self._envoyer_texte_ecran(
                    {"type": "clic", "x": point[0], "y": point[1]})

        await montrer(CHAMP_RECHERCHE, ANIM_CURSEUR_REMPLIR_MS)
        ecran = self._ecran_present()
        if ecran:
            self.regulateur.suspendre_descente(FRAPPE_MAX_S + 1.5)
        champ = await nav.saisir_recherche(texte, ecran)
        if champ.get("bouton"):
            await montrer(BOUTON_RECHERCHE, ANIM_CURSEUR_MS)
        await self._signaler_chargement(True)
        try:
            parti = await nav.lancer_recherche(bool(champ.get("bouton")))
        finally:
            await self._signaler_chargement(False)
        if not parti:
            raise ErreurPage("Le site n'a pas lancé la recherche.")
        finale = nav.url_actuelle()
        secu.valider_url(finale, resolveur=self.resolveur,
                         autoriser_local_test=self.autoriser_local_test)
        if self._ecran_present():
            await self._envoyer_adresse(finale)
            await nav.descente_douce()
        return await self._lire_page(f"Recherche « {texte} » faite sur le site.")

    async def _faire(self, action, demande):
        nav = self.navigateur
        if action == "ouvrir":
            url = secu.valider_url(
                demande.get("url"), resolveur=self.resolveur,
                autoriser_local_test=self.autoriser_local_test)
            if self._ecran_present():
                # L'adresse s'écrit à l'écran avant le chargement
                # (attente seulement si elle change vraiment).
                if await self._envoyer_adresse(url):
                    await asyncio.sleep(ANIM_ADRESSE_S)
            await self._signaler_chargement(True)
            try:
                await nav.ouvrir(url)
            finally:
                await self._signaler_chargement(False)
            # Redirection éventuelle : l'adresse finale est revérifiée
            # (l'interception l'a déjà bloquée si privée ; ceinture).
            finale = nav.url_actuelle()
            if finale and finale != "about:blank":
                secu.valider_url(
                    finale, resolveur=self.resolveur,
                    autoriser_local_test=self.autoriser_local_test)
            if self._ecran_present():       # souvent branché entre-temps
                await self._envoyer_adresse(finale)
                descente = getattr(nav, "descente_douce", None)
                if descente is not None and demande.get("descente", True):
                    try:
                        await descente()
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        pass        # l'animation ne casse pas l'action
            return await self._lire_page("Page ouverte.")
        if action == "rechercher":
            return await self._rechercher(str(demande.get("texte") or "").strip())
        if action == "lire":
            return await self._lire_page()
        if action == "liens":
            page = await nav.instantane()
            await self._verifier_refus(page)
            return formater_liens(page), page
        if action in ("cliquer", "valider"):
            cible = str(demande.get("cible") or "").strip()
            page = await nav.instantane()
            numero = self._resoudre_cible(cible, page)
            element = next((e for e in page["elements"]
                            if e["n"] == numero), {})
            libelle = element.get("libelle") or ""
            # Lot 19-5, contrôle à l'action : le vrai bouton visé décide.
            # « cliquer » sur un bouton qui engage (payer, envoyer,
            # supprimer, accepter…) est refusé ici, quelle que soit la
            # forme du code ; « valider » exige la preuve d'accord écrite
            # par le pont après la carte, consommée une fois. Refuser les
            # cookies reste un clic libre.
            raison_bouton = secu.bouton_sensible(
                libelle, element.get("genre"), element.get("href"))
            if action == "valider" and cible.isdigit():
                raise ErreurPage(
                    f"Écris le texte du bouton : page.py valider \"{libelle}\".")
            # Un seul oui suffit : « cliquer "Payer" » a déjà montré la carte.
            accord = (action == "valider" or bool(raison_bouton)) \
                and secu.consommer_preuve_valider(
                    [cible, libelle],
                    url=nav.url_actuelle() or page.get("url") or "",
                    donnees=self.donnees)
            if action == "cliquer" and raison_bouton and not accord:
                raise ErreurPage(
                    f"Bouton [{numero}] « {libelle} » refusé : "
                    f"{raison_bouton}. Demande l'accord de l'utilisateur, "
                    f"puis utilise page.py valider \"{libelle}\".")
            if action == "valider" and not accord:
                raise ErreurPage(
                    f"Bouton [{numero}] « {libelle} » refusé : accord de "
                    "l'utilisateur absent ou déjà utilisé. La carte "
                    "d'accord doit d'abord être acceptée.")
            ecran = self._ecran_present()
            if ecran:
                debut = time.monotonic()
                point = await self._trajet_curseur(
                    numero, ANIM_CURSEUR_MS, debut)
                if point is None and \
                        time.monotonic() - debut < ANIM_BUDGET_S - 0.5:
                    # Page remplacée / élément disparu pendant le
                    # trajet : relire et re-résoudre une fois (même
                    # libellé exigé), puis nouveau trajet court.
                    # La relecture renumérote la page : si ce n'est plus le
                    # même élément, cliquer l'ancien numéro viserait un
                    # AUTRE bouton, jamais accordé. On refuse.
                    avant = next((e for e in page["elements"]
                                  if e["n"] == numero), {})
                    page = await nav.instantane()
                    numero2 = self._resoudre_cible(cible, page)
                    apres = next((e for e in page["elements"]
                                  if e["n"] == numero2), {})
                    if any(avant.get(c) != apres.get(c)
                           for c in ("libelle", "genre", "href")):
                        raise ErreurPage("La page a changé avant le clic : "
                                         "relis la page.")
                    numero = numero2
                    point = await self._trajet_curseur(
                        numero, ANIM_CURSEUR_CORRECTION_MS, debut)
                if point is not None:
                    await self._envoyer_texte_ecran(
                        {"type": "clic", "x": point[0], "y": point[1]})
            await self._signaler_chargement(True)
            try:
                await nav.cliquer(numero)
            finally:
                await self._signaler_chargement(False)
            if ecran:
                await self._envoyer_adresse(nav.url_actuelle())
            return await self._lire_page(f"Cliqué : [{numero}] {libelle}")
        if action == "remplir":
            try:
                numero = int(demande.get("numero"))
            except (TypeError, ValueError):
                raise ErreurPage("Numéro de champ illisible : relis la page.")
            texte = str(demande.get("texte") or "")
            page = await nav.instantane()
            element = next((e for e in page["elements"]
                            if e["n"] == numero), None)
            if element is None:
                raise ErreurPage(f"Champ [{numero}] introuvable : "
                                 "relis la page.")
            # Refus sensible AVANT toute animation ou frappe.
            if secu.champ_sensible(element.get("type"),
                                   element.get("autocomplete"),
                                   element.get("nom"), element.get("libelle")):
                raise ErreurPage(
                    f"Champ [{numero}] refusé : mot de passe ou carte "
                    "bancaire, jamais rempli par SAM. "
                    "L'utilisateur le saisit lui-même.")
            taper = getattr(nav, "taper", None)
            if (self._ecran_present() and taper is not None
                    and element.get("type") in TYPES_CHAMP_FRAPPE
                    and not any(c in texte for c in "\n\r\t")):
                debut = time.monotonic()
                point = await self._trajet_curseur(
                    numero, ANIM_CURSEUR_REMPLIR_MS, debut)
                if point is None and \
                        time.monotonic() - debut < ANIM_BUDGET_S - 0.5:
                    # Page remplacée pendant le trajet : relire,
                    # re-vérifier identité et sensibilité du champ
                    # avant toute frappe.
                    page = await nav.instantane()
                    element2 = next((e for e in page["elements"]
                                     if e["n"] == numero), None)
                    if element2 is None or \
                            element2.get("libelle") != element.get("libelle") \
                            or element2.get("type") != element.get("type") \
                            or element2.get("nom") != element.get("nom"):
                        raise ErreurPage(
                            f"Champ [{numero}] introuvable : "
                            "relis la page.")
                    if secu.champ_sensible(
                            element2.get("type"),
                            element2.get("autocomplete"),
                            element2.get("nom"), element2.get("libelle")):
                        raise ErreurPage(
                            f"Champ [{numero}] refusé : mot de passe ou "
                            "carte bancaire, jamais rempli par SAM. "
                            "L'utilisateur le saisit lui-même.")
                    element = element2
                    point = await self._trajet_curseur(
                        numero, ANIM_CURSEUR_CORRECTION_MS, debut)
                if point is not None:
                    await self._envoyer_texte_ecran(
                        {"type": "clic", "x": point[0], "y": point[1]})
                    budget = min(FRAPPE_MAX_S, max(
                        0.15, ANIM_BUDGET_S - (time.monotonic() - debut)))
                    # Frappe volontairement lente : pas une saturation.
                    self.regulateur.suspendre_descente(budget + 1.0)
                    await taper(numero, texte, budget)
                    return (f"Champ [{numero}] "
                            f"{element.get('libelle') or ''} rempli.", page)
            await nav.remplir(numero, texte)
            return (f"Champ [{numero}] {element.get('libelle') or ''} "
                    "rempli.", page)
        if action == "defiler":
            defiler_doux = getattr(nav, "defiler_doux", None)
            if self._ecran_present() and defiler_doux is not None:
                try:
                    await defiler_doux()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    await nav.defiler()
            else:
                await nav.defiler()
            return await self._lire_page("Page défilée.", suite=True)
        if action == "retour":
            ecran = self._ecran_present()
            await self._signaler_chargement(True)
            try:
                revenu = await nav.retour()
            finally:
                await self._signaler_chargement(False)
            if not revenu:
                raise ErreurPage("Pas de page précédente.")
            if ecran:
                await self._envoyer_adresse(nav.url_actuelle())
            return await self._lire_page("Retour à la page précédente.")
        if action == "clic":
            try:
                x, y = float(demande["x"]), float(demande["y"])
            except (KeyError, TypeError, ValueError):
                raise ErreurPage("Coordonnées de clic illisibles.")
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                raise ErreurPage("Coordonnées de clic hors de l'écran.")
            ecran = self._ecran_present()
            if ecran:
                # Cercle au moment réel du clic, juste avant lui.
                await self._envoyer_texte_ecran(
                    {"type": "clic", "x": x, "y": y})
            await nav.clic(x, y)
            if ecran:
                await self._envoyer_adresse(nav.url_actuelle())
            return await self._lire_page("Clic fait.")
        raise ErreurPage(f"Action inconnue : {action or '(vide)'}.")

    @staticmethod
    def _resoudre_cible(cible, page):
        elements = page.get("elements") or []
        if cible.isdigit():
            numero = int(cible)
            if any(e["n"] == numero for e in elements):
                return numero
            raise ErreurPage(f"Élément [{numero}] introuvable : "
                             "relis la page.")
        if not cible:
            raise ErreurPage("Dis quoi cliquer : un numéro ou un texte.")
        bas = cible.lower()
        exacts = [e for e in elements
                  if str(e.get("libelle") or "").strip().lower() == bas]
        if len(exacts) == 1:
            return exacts[0]["n"]
        partiels = [e for e in elements
                    if bas in str(e.get("libelle") or "").lower()]
        if len(partiels) == 1:
            return partiels[0]["n"]
        if not partiels:
            raise ErreurPage(f"Rien à cliquer pour « {cible} » : "
                             "relis la page.")
        choix = ", ".join(f"[{e['n']}] {e.get('libelle')}"
                          for e in partiels[:6])
        raise ErreurPage(f"Plusieurs éléments pour « {cible} » : {choix}. "
                         "Donne le numéro.")

    # -- écran WebSocket
    async def _signaler_chargement(self, actif):
        self.navigateur.en_chargement = actif
        self.regulateur.en_chargement = actif
        if not actif:
            self.regulateur.suspendre_descente(1.0)
        await self._envoyer_etat(force=True)

    async def _envoyer_etat(self, force=False):
        if self.client_ecran is None:
            return
        etat = {"type": "etat",
                "chargement": bool(getattr(self.navigateur,
                                           "en_chargement", False)),
                **self.regulateur.stats()}
        cle = (etat["chargement"], etat["palier"])
        if not force and cle == self._dernier_etat_envoye:
            return
        self._dernier_etat_envoye = cle
        await self._envoyer_texte_ecran(etat)

    async def _envoyer_texte_ecran(self, donnees):
        client = self.client_ecran
        if client is None:
            return
        async with client.verrou:
            try:
                client.ecrivain.write(
                    _frame_ws(0x1, json.dumps(donnees).encode("utf-8")))
                await client.ecrivain.drain()
            except Exception:
                pass

    def _sur_image(self, jpeg):
        """Rappel du screencast : une seule image en attente, la plus
        récente ; l'ancienne non envoyée est jetée."""
        client = self.client_ecran
        if client is None or self.regulateur.pause:
            return
        self.regulateur.image_recue()
        client.sequence += 1
        if client.derniere is not None:
            if client.attend_accuse:
                self.regulateur.image_jetee()
            else:
                self.regulateur.image_limitee()
        client.derniere = (client.sequence, jpeg)
        if not client.attend_accuse and self._boucle is not None:
            # Rappel CDP (boucle du service) ; call_soon_threadsafe
            # couvre aussi un rappel venu d'un autre fil (tests).
            self._boucle.call_soon_threadsafe(
                lambda: self._lancer_tache(self._envoyer_image(client)))

    async def _envoyer_image(self, client):
        async with client.verrou:
            if client.derniere is None or client.attend_accuse:
                return
            attente = client.prochain_envoi - time.monotonic()
            if attente > 0:
                # Cadence 30 img/s : l'image la plus récente part au
                # prochain créneau, les intermédiaires sont limitées.
                if not client.envoi_programme and self._boucle is not None:
                    client.envoi_programme = True
                    self._boucle.call_later(
                        attente, lambda: self._lancer_tache(
                            self._envoyer_image_programme(client)))
                return
            sequence, jpeg = client.derniere
            client.derniere = None
            client.sequence_envoyee = sequence
            client.attend_accuse = True
            client.instant_envoi = time.monotonic()
            client.prochain_envoi = client.instant_envoi + 1.0 / CIBLE_IMG_S
            try:
                client.ecrivain.write(_frame_ws(0x2, jpeg))
                await client.ecrivain.drain()
            except Exception:
                client.attend_accuse = False

    async def _envoyer_image_programme(self, client):
        client.envoi_programme = False
        await self._envoyer_image(client)

    async def _sur_accuse(self, client):
        if not client.attend_accuse:
            return                      # accusé d'une frame texte, etc.
        retard = None
        if client.instant_envoi is not None:
            retard = (time.monotonic() - client.instant_envoi) * 1000.0
        client.attend_accuse = False
        self.regulateur.image_livree(retard)
        nouveau = self.regulateur.evaluer()
        if nouveau is not None:
            try:
                await self.navigateur.changer_palier(nouveau)
            except Exception:
                pass
            await self._envoyer_etat(force=True)
        if client.derniere is not None:
            await self._envoyer_image(client)

    async def _sur_controle(self, client, texte):
        try:
            message = json.loads(texte)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        action = str(message.get("action") or "")
        nouveau = None
        if message.get("type") == "controle":
            nouveau = self.regulateur.fixer_palier_max(
                message.get("palier_max"))
            action = "palier_max"
        elif message.get("type") == "stats":
            self.regulateur.stats_client(
                message.get("fps"), message.get("retard_ms"),
                message.get("jetees"))
            if "palier_max" in message:
                nouveau = self.regulateur.fixer_palier_max(
                    message.get("palier_max"))
            action = "stats"
            nouveau_palier = self.regulateur.evaluer()
            if nouveau_palier is not None:
                nouveau = nouveau_palier
        if action == "palier_max":
            nouveau = self.regulateur.fixer_palier_max(
                message.get("valeur"))
        elif action == "batterie":
            if message.get("valeur"):
                nouveau = self.regulateur.fixer_palier_max(PALIER_BATTERIE)
            else:
                self.regulateur.palier_max = len(PALIERS) - 1
        elif action == "pause":
            self.regulateur.pause = True
            try:
                await self.navigateur.arreter_ecran()
            except Exception:
                pass
        elif action == "reprise":
            self.regulateur.pause = False
            try:
                await self.navigateur.demarrer_ecran(
                    self._sur_image, self.regulateur.palier)
            except ErreurPage:
                pass
        elif action == "clic":
            try:
                x, y = float(message["x"]), float(message["y"])
            except (KeyError, TypeError, ValueError):
                return
            if 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
                await self._envoyer_texte_ecran(
                    {"type": "clic", "x": x, "y": y})
                try:
                    await self.navigateur.clic(x, y)
                except Exception:
                    pass
        if nouveau is not None:
            try:
                await self.navigateur.changer_palier(nouveau)
            except Exception:
                pass
        if action != "clic":            # le clic a déjà son écho
            await self._envoyer_etat(force=True)

    async def _sur_ecran(self, lecteur, ecrivain, entetes, morceaux):
        parametres = urllib.parse.parse_qs(morceaux.query)
        jeton = (parametres.get("jeton") or [""])[0]
        if not self._jeton_ok(jeton):
            await self._repondre_json(ecrivain, 403,
                                      {"ok": False, "texte": "Jeton refusé."})
            return
        if not secu.origine_autorisee(entetes.get("origin")):
            await self._repondre_json(
                ecrivain, 403, {"ok": False, "texte": "Origine refusée."})
            return
        cle = entetes.get("sec-websocket-key") or ""
        if entetes.get("upgrade", "").lower() != "websocket" or not cle:
            await self._repondre_json(
                ecrivain, 400, {"ok": False, "texte": "WebSocket attendu."})
            return
        accept = base64.b64encode(hashlib.sha1(
            (cle + GUID_WS).encode("ascii")).digest()).decode("ascii")
        ecrivain.write((
            "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode("ascii"))
        await ecrivain.drain()
        # Un seul écran à la fois : le nouveau remplace l'ancien.
        ancien, self.client_ecran = self.client_ecran, None
        if ancien is not None:
            try:
                ancien.ecrivain.close()
            except Exception:
                pass
        client = ClientEcran(ecrivain)
        self.client_ecran = client
        self._adresse_envoyee = None    # nouvel écran : tout renvoyer
        self.regulateur.suspendre_descente(1.5)
        self.derniere_activite = time.monotonic()
        self.regulateur.pause = False
        try:
            await self.navigateur.demarrer_ecran(
                self._sur_image, self.regulateur.palier)
        except ErreurPage as exc:
            await self._envoyer_texte_ecran(
                {"type": "etat", "chargement": False,
                 "erreur": str(exc), **self.regulateur.stats()})
        await self._envoyer_etat(force=True)
        # Barre d'adresse à jour dès la connexion, même en pleine
        # session (domaine + chemin seulement).
        await self._envoyer_adresse(self.navigateur.url_actuelle())
        try:
            await self._boucle_ws(lecteur, client)
        finally:
            if self.client_ecran is client:
                self.client_ecran = None
                self._adresse_envoyee = None
                # Plus de client : screencast arrêté (bloc replié,
                # fenêtre cachée, front fermé).
                try:
                    await self.navigateur.arreter_ecran()
                except Exception:
                    pass
            try:
                ecrivain.close()
            except Exception:
                pass

    async def _boucle_ws(self, lecteur, client):
        tampon = b""
        while not self.en_arret.is_set():
            try:
                morceau = await lecteur.read(65536)
            except Exception:
                return
            if not morceau:
                return
            tampon += morceau
            while True:
                frame, tampon = _lire_frame_ws(tampon)
                if frame is None:
                    break
                opcode, charge = frame
                if opcode == 0x8:                       # close
                    return
                if opcode == 0x9:                       # ping -> pong
                    async with client.verrou:
                        client.ecrivain.write(_frame_ws(0xA, charge))
                        await client.ecrivain.drain()
                elif opcode == 0x2:                     # accusé (1 octet)
                    if charge:
                        await self._sur_accuse(client)
                elif opcode == 0x1:                     # contrôle JSON
                    texte = charge.decode("utf-8", "replace")
                    if len(texte) <= 1024:
                        await self._sur_controle(client, texte)


def _frame_ws(opcode, charge):
    entete = bytes([0x80 | opcode])
    longueur = len(charge)
    if longueur < 126:
        entete += bytes([longueur])
    elif longueur < 65536:
        entete += bytes([126]) + struct.pack(">H", longueur)
    else:
        entete += bytes([127]) + struct.pack(">Q", longueur)
    return entete + charge


def _lire_frame_ws(tampon):
    """(opcode, charge) + reste, ou (None, tampon) si incomplet.
    Frames client masquées (RFC 6455), fragmentation non gérée :
    l'accusé fait un octet, le contrôle est borné à 1 Ko."""
    if len(tampon) < 2:
        return None, tampon
    opcode = tampon[0] & 0x0F
    masque = tampon[1] & 0x80
    longueur = tampon[1] & 0x7F
    position = 2
    if longueur == 126:
        if len(tampon) < position + 2:
            return None, tampon
        longueur = struct.unpack(">H", tampon[position:position + 2])[0]
        position += 2
    elif longueur == 127:
        if len(tampon) < position + 8:
            return None, tampon
        longueur = struct.unpack(">Q", tampon[position:position + 8])[0]
        position += 8
    if longueur > 65536:
        return (0x8, b""), b""
    cle_masque = b""
    if masque:
        if len(tampon) < position + 4:
            return None, tampon
        cle_masque = tampon[position:position + 4]
        position += 4
    if len(tampon) < position + longueur:
        return None, tampon
    charge = tampon[position:position + longueur]
    if masque:
        charge = bytes(b ^ cle_masque[i % 4] for i, b in enumerate(charge))
    return (opcode, charge), tampon[position + longueur:]


# ── entrée du processus ─────────────────────────────────────────────────────
def _lire_jeton():
    jeton = os.environ.pop("MAREXGEN_PAGE_JETON", "").strip()
    if jeton:
        return jeton
    ligne = sys.stdin.readline()
    return ligne.strip()


def main():
    jeton = _lire_jeton()
    if not jeton:
        print("Service page : jeton absent, arrêt.", file=sys.stderr)
        return 2
    service = ServicePage(jeton)

    def _nettoyer():
        # Dernier recours (plantage) : état effacé, navigateur enfant
        # fermé si son pid est connu. Le chemin normal passe par
        # arreter() dans le finally ci-dessous.
        service._effacer_etat()
        pid = getattr(service.navigateur, "pid_navigateur", None)
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        profil = getattr(service.navigateur, "_profil", None)
        if profil:
            shutil.rmtree(profil, ignore_errors=True)

    atexit.register(_nettoyer)

    async def _rouler():
        boucle = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                boucle.add_signal_handler(
                    sig, lambda: asyncio.ensure_future(service.arreter()))
            except (NotImplementedError, RuntimeError):
                # Windows : pas de add_signal_handler ; l'arrêt passe
                # par fermer / inactivité / fin du processus parent.
                signal.signal(sig, lambda *_: asyncio.ensure_future(
                    service.arreter()))
        await service.demarrer()
        try:
            await service.en_arret.wait()
        finally:
            await service.arreter()

    try:
        asyncio.run(_rouler())
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
