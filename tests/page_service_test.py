"""Tests du service page, sans internet : faux navigateur injecté,
vrai serveur HTTP/WebSocket local du service."""
import asyncio
import base64
import http.client
import json
import os
import socket
import struct
import sys
import threading
import time

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

import page_securite as secu
import page_service as svc

JETON = "jeton-de-test"


def page_exemple(texte="Bienvenue sur la page.", statut=200, elements=None):
    return {"titre": "Exemple", "url": "https://exemple.com/",
            "texte": texte, "statut": statut,
            "elements": elements if elements is not None else [
                {"n": 1, "genre": "lien", "libelle": "Articles",
                 "href": "https://exemple.com/articles"},
                {"n": 2, "genre": "champ", "libelle": "Recherche",
                 "type": "search", "autocomplete": None},
                {"n": 3, "genre": "champ", "libelle": "Mot de passe",
                 "type": "password", "autocomplete": "current-password"},
                {"n": 4, "genre": "champ", "libelle": "Carte",
                 "type": "text", "autocomplete": "cc-number"},
                {"n": 5, "genre": "bouton", "libelle": "Envoyer"},
            ]}


class FauxNavigateur:
    def __init__(self, pages=None, lenteur=0.0):
        self.pages = pages or {"https://exemple.com/": page_exemple()}
        self.lenteur = lenteur
        self.url = "about:blank"
        self.historique = []
        self.dernier_statut = None
        self.en_chargement = False
        self.ferme = False
        self.annule = False
        self.remplis = []
        self.clics = []
        self.rappel_image = None
        self.palier = None
        self.ecran_arrete = False
        # Lot 14d-bis : animation enregistrée (jamais appelée sans écran)
        self.animations = []
        self.journal = []
        self.positions = {}             # numero -> (x, y) ou [points...]
        self.positions_absentes = set()

    def url_actuelle(self):
        return self.url

    def _page(self):
        return self.pages[self.url]

    async def ouvrir(self, url):
        self.journal.append("ouvrir")
        if self.lenteur:
            await asyncio.sleep(self.lenteur)
        self.historique.append(self.url)
        cible = self.pages.get(url, page_exemple())
        self.url = cible.get("redirection") or url
        if self.url in self.pages:
            self.dernier_statut = self.pages[self.url]["statut"]
        return self.dernier_statut

    async def instantane(self):
        page = dict(self._page())
        page["url"] = self.url
        return page

    async def cliquer(self, numero):
        self.journal.append("cliquer")
        self.clics.append(numero)
        element = next(e for e in self._page()["elements"]
                       if e["n"] == numero)
        if element.get("href") in self.pages:
            self.historique.append(self.url)
            self.url = element["href"]
            self.dernier_statut = self._page()["statut"]

    async def remplir(self, numero, texte):
        self.journal.append("remplir")
        self.remplis.append((numero, texte))

    async def defiler(self):
        self.journal.append("defiler")

    async def position_element(self, numero, amener=False):
        self.animations.append(("position", numero, amener))
        if numero in self.positions_absentes:
            return None
        point = self.positions.get(numero, (0.5, 0.25))
        if isinstance(point, list):
            return point.pop(0) if len(point) > 1 else point[0]
        return point

    async def descente_douce(self, fraction=0.9, ms=600):
        self.animations.append(("descente", fraction, ms))

    async def defiler_doux(self):
        self.animations.append(("defiler_doux",))
        self.journal.append("defiler_doux")

    async def taper(self, numero, texte, budget_s):
        self.animations.append(("taper", numero, budget_s))
        self.journal.append("taper")
        self.remplis.append((numero, texte))

    async def retour(self):
        if not self.historique or self.historique[-1] == "about:blank":
            return False
        self.url = self.historique.pop()
        self.dernier_statut = self._page()["statut"]
        return True

    async def clic(self, x, y):
        self.clics.append((x, y))

    async def annuler(self):
        self.annule = True
        self.en_chargement = False

    async def fermer(self):
        self.ferme = True

    async def demarrer_ecran(self, rappel, palier):
        self.rappel_image = rappel
        self.palier = palier
        self.ecran_arrete = False

    async def changer_palier(self, palier):
        self.palier = palier

    async def arreter_ecran(self):
        self.rappel_image = None
        self.ecran_arrete = True

    def pousser_image(self, jpeg):
        if self.rappel_image:
            self.rappel_image(jpeg)


class ServiceEnThread:
    def __init__(self, tmp_path, navigateur=None, **options):
        self.navigateur = navigateur or FauxNavigateur()
        self.service = svc.ServicePage(
            JETON, donnees=str(tmp_path), navigateur=self.navigateur,
            resolveur=lambda h: ["8.8.8.8"], **options)
        self.boucle = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._rouler, daemon=True)

    def _rouler(self):
        asyncio.set_event_loop(self.boucle)
        self.boucle.run_until_complete(self.service.demarrer())
        self.boucle.run_forever()

    def __enter__(self):
        self.thread.start()
        limite = time.time() + 5
        while self.service.port is None and time.time() < limite:
            time.sleep(0.01)
        assert self.service.port
        return self

    def __exit__(self, *_):
        futur = asyncio.run_coroutine_threadsafe(
            self.service.arreter(), self.boucle)
        try:
            futur.result(timeout=5)
        except Exception:
            pass
        self.boucle.call_soon_threadsafe(self.boucle.stop)
        self.thread.join(timeout=5)

    def action(self, demande, jeton=JETON):
        connexion = http.client.HTTPConnection(
            "127.0.0.1", self.service.port, timeout=10)
        connexion.request("POST", "/action",
                          body=json.dumps(demande).encode(),
                          headers={"X-Jeton": jeton,
                                   "Content-Type": "application/json"})
        reponse = connexion.getresponse()
        corps = json.loads(reponse.read().decode())
        connexion.close()
        return reponse.status, corps


def test_jeton_faux_403_rien_fait(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        code, corps = s.action({"action": "ouvrir",
                                "url": "https://exemple.com/"},
                               jeton="mauvais")
        assert code == 403 and not corps["ok"]
        assert s.navigateur.url == "about:blank"


def test_ouvrir_lire_liens_cliquer(tmp_path):
    pages = {"https://exemple.com/": page_exemple(),
             "https://exemple.com/articles": page_exemple("Les articles.")}
    pages["https://exemple.com/articles"]["url"] = \
        "https://exemple.com/articles"
    with ServiceEnThread(tmp_path, FauxNavigateur(pages)) as s:
        code, corps = s.action({"action": "ouvrir",
                                "url": "https://exemple.com/"})
        assert code == 200 and corps["ok"]
        assert "[1] lien : Articles" in corps["texte"]
        assert len(corps["texte"]) <= 6000
        _c, corps = s.action({"action": "liens"})
        assert "Articles" in corps["texte"] and "Envoyer" not in corps["texte"]
        _c, corps = s.action({"action": "cliquer", "cible": "Articles"})
        assert corps["ok"] and "Les articles." in corps["texte"]
        _c, corps = s.action({"action": "retour"})
        assert corps["ok"] and "Bienvenue" in corps["texte"]
        _c, corps = s.action({"action": "cliquer", "cible": "introuvable"})
        assert not corps["ok"]


def test_lire_coupe_6000_elements_preserves(tmp_path):
    page = page_exemple(texte="mot " * 5000)
    with ServiceEnThread(tmp_path, FauxNavigateur(
            {"https://exemple.com/": page})) as s:
        s.action({"action": "ouvrir", "url": "https://exemple.com/"})
        _c, corps = s.action({"action": "lire"})
        assert len(corps["texte"]) <= 6000
        assert "Texte, partie 1 sur 5" in corps["texte"]
        assert "[5] bouton : Envoyer" in corps["texte"]


def test_remplir_sensible_refuse(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        s.action({"action": "ouvrir", "url": "https://exemple.com/"})
        for numero in (3, 4):
            _c, corps = s.action({"action": "remplir", "numero": numero,
                                  "texte": "secret"})
            assert not corps["ok"] and "refusé" in corps["texte"]
        assert s.navigateur.remplis == []
        _c, corps = s.action({"action": "remplir", "numero": 2,
                              "texte": "bonjour"})
        assert corps["ok"] and s.navigateur.remplis == [(2, "bonjour")]
        assert "bonjour" not in corps["texte"]


@pytest.mark.parametrize("statut,texte", [
    (403, "interdit"), (401, ""), (429, ""),
    (200, "Access Denied"), (200, "complete the captcha"),
])
def test_refus_site_prefixe(tmp_path, statut, texte):
    page = page_exemple(texte=texte, statut=statut)
    with ServiceEnThread(tmp_path, FauxNavigateur(
            {"https://exemple.com/": page})) as s:
        _c, corps = s.action({"action": "ouvrir",
                              "url": "https://exemple.com/"})
        assert not corps["ok"]
        assert corps["texte"].startswith("REFUS_SITE: ")


def test_ip_privee_directe_par_nom_redirection(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        _c, corps = s.action({"action": "ouvrir",
                              "url": "http://192.168.1.1/"})
        assert not corps["ok"] and "privée" in corps["texte"]
    # Par nom : le résolveur injecté rend une adresse privée.
    with ServiceEnThread(tmp_path) as s:
        s.service.resolveur = lambda h: ["10.0.0.9"]
        _c, corps = s.action({"action": "ouvrir",
                              "url": "https://exemple.com/"})
        assert not corps["ok"] and "privée" in corps["texte"]
    # Par redirection : l'adresse finale privée est refusée.
    page = page_exemple()
    page["redirection"] = "http://10.0.0.9/interne"
    with ServiceEnThread(tmp_path, FauxNavigateur(
            {"https://exemple.com/": page})) as s:
        _c, corps = s.action({"action": "ouvrir",
                              "url": "https://exemple.com/"})
        assert not corps["ok"] and "privée" in corps["texte"]


def test_delai_action(tmp_path):
    navigateur = FauxNavigateur(lenteur=5)
    with ServiceEnThread(tmp_path, navigateur, delai_action=0.3) as s:
        debut = time.time()
        _c, corps = s.action({"action": "ouvrir",
                              "url": "https://exemple.com/"})
        assert time.time() - debut < 3
        assert not corps["ok"] and "trop longue" in corps["texte"]
        assert navigateur.annule


def test_stop_coupe_action(tmp_path):
    navigateur = FauxNavigateur(lenteur=5)
    with ServiceEnThread(tmp_path, navigateur) as s:
        resultat = {}
        fil = threading.Thread(target=lambda: resultat.update(
            corps=s.action({"action": "ouvrir",
                            "url": "https://exemple.com/"})[1]))
        fil.start()
        time.sleep(0.3)
        _c, corps = s.action({"action": "stop"})
        assert corps["ok"] and navigateur.annule
        fil.join(timeout=5)
        assert not resultat["corps"]["ok"]


def test_fermer_navigateur_et_etat(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        etat = secu.chemin_etat(str(tmp_path))
        assert os.path.exists(etat)
        with open(etat, encoding="utf-8") as f:
            donnees = json.load(f)
        assert donnees["port"] == s.service.port
        assert donnees["pid"] == os.getpid()
        _c, corps = s.action({"action": "fermer"})
        assert corps["ok"]
        limite = time.time() + 5
        while not s.navigateur.ferme and time.time() < limite:
            time.sleep(0.02)
        assert s.navigateur.ferme
        assert not os.path.exists(etat)


def test_inactivite_arrete(tmp_path):
    with ServiceEnThread(tmp_path, delai_inactivite=0.5) as s:
        limite = time.time() + 5
        while not s.navigateur.ferme and time.time() < limite:
            time.sleep(0.05)
        assert s.navigateur.ferme


# ── écran WebSocket ─────────────────────────────────────────────────────────
def _frame_client(opcode, charge):
    masque = b"\x01\x02\x03\x04"
    entete = bytes([0x80 | opcode])
    if len(charge) < 126:
        entete += bytes([0x80 | len(charge)])
    else:
        entete += bytes([0x80 | 126]) + struct.pack(">H", len(charge))
    return entete + masque + bytes(
        b ^ masque[i % 4] for i, b in enumerate(charge))


class ClientWS:
    def __init__(self, port, jeton=JETON, origine=None):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        cle = base64.b64encode(b"0123456789abcdef").decode()
        requete = (f"GET /ecran?jeton={jeton} HTTP/1.1\r\n"
                   "Host: 127.0.0.1\r\nUpgrade: websocket\r\n"
                   "Connection: Upgrade\r\n"
                   f"Sec-WebSocket-Key: {cle}\r\n"
                   "Sec-WebSocket-Version: 13\r\n")
        if origine:
            requete += f"Origin: {origine}\r\n"
        requete += "\r\n"
        self.sock.sendall(requete.encode())
        self.tampon = b""
        while b"\r\n\r\n" not in self.tampon:
            morceau = self.sock.recv(4096)
            assert morceau
            self.tampon += morceau
        entetes, self.tampon = self.tampon.split(b"\r\n\r\n", 1)
        self.statut = int(entetes.split(b" ")[1])

    def lire_frame(self, delai=5):
        self.sock.settimeout(delai)
        while True:
            if len(self.tampon) >= 2:
                opcode = self.tampon[0] & 0x0F
                longueur = self.tampon[1] & 0x7F
                position = 2
                if longueur == 126:
                    if len(self.tampon) < 4:
                        pass
                    else:
                        longueur = struct.unpack(
                            ">H", self.tampon[2:4])[0]
                        position = 4
                elif longueur == 127:
                    if len(self.tampon) < 10:
                        pass
                    else:
                        longueur = struct.unpack(
                            ">Q", self.tampon[2:10])[0]
                        position = 10
                if len(self.tampon) >= position + longueur:
                    charge = self.tampon[position:position + longueur]
                    self.tampon = self.tampon[position + longueur:]
                    return opcode, charge
            morceau = self.sock.recv(65536)
            assert morceau, "connexion fermée"
            self.tampon += morceau

    def envoyer(self, opcode, charge):
        self.sock.sendall(_frame_client(opcode, charge))

    def fermer(self):
        self.sock.close()


def test_ecran_jeton_et_origine(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        client = ClientWS(s.service.port, jeton="mauvais")
        assert client.statut == 403
        client.fermer()
        client = ClientWS(s.service.port, origine="https://exemple.com")
        assert client.statut == 403
        client.fermer()
        client = ClientWS(s.service.port, origine="http://wails.localhost")
        assert client.statut == 101
        opcode, charge = client.lire_frame()
        assert opcode == 0x1
        etat = json.loads(charge.decode())
        assert etat["type"] == "etat" and etat["palier"] == "854x480"
        client.fermer()
        limite = time.time() + 5
        while not s.navigateur.ecran_arrete and time.time() < limite:
            time.sleep(0.02)
        assert s.navigateur.ecran_arrete      # screencast arrêté sans client


def test_ecran_image_plus_recente_jetee(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        client = ClientWS(s.service.port)
        assert client.statut == 101
        client.lire_frame()                    # état initial
        s.navigateur.pousser_image(b"image-1")
        opcode, charge = client.lire_frame()
        assert opcode == 0x2 and charge == b"image-1"
        # Sans accusé : 2 et 3 arrivent, 2 est jetée, seule 3 part.
        s.navigateur.pousser_image(b"image-2")
        s.navigateur.pousser_image(b"image-3")
        time.sleep(0.1)
        client.envoyer(0x2, b"\x01")          # accusé un octet
        # Des frames texte d'état peuvent s'intercaler : on les saute.
        opcode, charge = client.lire_frame()
        while opcode == 0x1:
            opcode, charge = client.lire_frame()
        assert opcode == 0x2 and charge == b"image-3"
        client.envoyer(0x2, b"\x01")
        _c, corps = s.action({"action": "etat"})
        assert corps["ecran"]["jetees"] == 1
        assert corps["ecran"]["livrees"] == 2
        client.fermer()


def test_ecran_controles(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        client = ClientWS(s.service.port)
        client.lire_frame()
        client.envoyer(0x1, json.dumps(
            {"action": "palier_max", "valeur": "640x360"}).encode())
        opcode, charge = client.lire_frame()
        assert json.loads(charge.decode())["palier"] == "640x360"
        assert s.navigateur.palier == 0
        client.envoyer(0x1, json.dumps(
            {"action": "clic", "x": 0.5, "y": 0.25}).encode())
        opcode, charge = client.lire_frame()
        message = json.loads(charge.decode())
        assert message == {"type": "clic", "x": 0.5, "y": 0.25}
        time.sleep(0.1)
        assert (0.5, 0.25) in s.navigateur.clics
        client.envoyer(0x1, json.dumps({"action": "pause"}).encode())
        client.lire_frame()
        assert s.navigateur.ecran_arrete
        client.fermer()


# ── régulateur de paliers ───────────────────────────────────────────────────
class Horloge:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def _livrer(regulateur, horloge, nombre, pas, retard_ms=10):
    for _ in range(nombre):
        horloge.t += pas
        regulateur.image_livree(retard_ms)


def test_regulateur_descente_rapide():
    horloge = Horloge()
    reg = svc.RegulateurEcran(horloge=horloge)
    reg.palier = 3
    _livrer(reg, horloge, 25, 1 / 30)      # chauffe dépassée
    # 10 img/s livrées, images jetées, accusé lent : descente < 1 s.
    debut = horloge.t
    for _ in range(8):
        horloge.t += 0.1
        reg.image_jetee()
        reg.image_livree(250)
    assert horloge.t - debut < 1.0
    assert reg.evaluer() == 2


def test_regulateur_presque_immobile_pas_de_descente():
    horloge = Horloge()
    reg = svc.RegulateurEcran(horloge=horloge)
    _livrer(reg, horloge, 3, 0.3, retard_ms=5)   # ~3 img/s : immobile
    assert reg.evaluer() is None
    assert reg.palier == svc.PALIER_DEPART


def test_regulateur_mouvement_sous_24_descend_meme_sans_saturation():
    # PC chargé : le navigateur produit lentement, l'accusé reste
    # rapide ; descendre soulage quand même (contrat écran).
    horloge = Horloge()
    reg = svc.RegulateurEcran(horloge=horloge)
    reg.palier = 3
    _livrer(reg, horloge, 25, 1 / 30)
    _livrer(reg, horloge, 12, 1 / 15, retard_ms=5)   # 15 img/s
    assert reg.evaluer() == 2


def test_regulateur_grace_demarrage_et_chargement():
    horloge = Horloge()
    reg = svc.RegulateurEcran(horloge=horloge)
    reg.palier = 3
    reg.suspendre_descente(5)
    _livrer(reg, horloge, 25, 1 / 15, retard_ms=5)
    assert reg.evaluer() is None
    horloge.t += 2
    reg.en_chargement = True
    _livrer(reg, horloge, 25, 1 / 15, retard_ms=5)
    assert reg.evaluer() is None


def test_regulateur_montee_apres_fluide_et_attente():
    horloge = Horloge()
    reg = svc.RegulateurEcran(horloge=horloge)
    _livrer(reg, horloge, 25, 1 / 30)
    # Descente d'abord (palier 1 -> 0).
    for _ in range(8):
        horloge.t += 0.1
        reg.image_jetee()
        reg.image_livree(300)
    assert reg.evaluer() == 0
    descente = horloge.t
    # Fluide 30 img/s : pas de remontée avant 10 s après la descente.
    resultat = None
    while horloge.t < descente + 9.5:
        _livrer(reg, horloge, 3, 1 / 30)
        resultat = reg.evaluer()
        assert resultat is None
    while horloge.t < descente + 12 and resultat is None:
        _livrer(reg, horloge, 3, 1 / 30)
        resultat = reg.evaluer()
    assert resultat == 1


def test_regulateur_palier_max_et_batterie():
    reg = svc.RegulateurEcran(horloge=Horloge())
    reg.palier = 3
    assert reg.fixer_palier_max("854x480") == 1
    assert reg.fixer_palier_max(0) == 0
    assert reg.fixer_palier_max("nimporte") is None


# ── choix du navigateur / profil temporaire (faux Playwright) ───────────────
class FaussePagePW:
    url = "about:blank"
    viewport_size = {"width": 1280, "height": 720}
    main_frame = object()

    def on(self, *_):
        pass


class FauxContextePW:
    def __init__(self):
        self.pages = [FaussePagePW()]
        self.ferme = False

    async def route(self, *_):
        pass

    def on(self, *_):
        pass

    async def new_cdp_session(self, _page):
        raise RuntimeError("pas de cdp dans le faux")

    async def close(self):
        self.ferme = True


class FauxPlaywright:
    def __init__(self, echecs):
        self.echecs = echecs
        self.essais = []
        self.kwargs = []
        self.profils = []
        self.contexte = FauxContextePW()
        self.chromium = self

    async def launch_persistent_context(self, profil, **kwargs):
        canal = kwargs.get("channel", "chromium")
        self.essais.append(canal)
        self.kwargs.append(kwargs)
        self.profils.append(profil)
        if canal in self.echecs:
            raise RuntimeError(f"{canal} absent")
        return self.contexte

    async def stop(self):
        pass


def _navigateur_avec(faux):
    async def fabrique():
        return faux
    return svc.NavigateurPlaywright(playwright_factory=fabrique)


def test_choix_navigateur_ordre_et_echecs():
    faux = FauxPlaywright(echecs={"chrome", "msedge"})
    nav = _navigateur_avec(faux)
    asyncio.run(nav._demarrer())
    assert faux.essais == ["chrome", "msedge", "chromium"]
    assert nav.canal == "chromium"
    assert all(k["accept_downloads"] is False for k in faux.kwargs)
    assert all(k["headless"] is True for k in faux.kwargs)
    profil = faux.profils[-1]
    assert os.path.isdir(profil)
    asyncio.run(nav.fermer())
    assert not os.path.exists(profil)          # profil temporaire effacé
    assert faux.contexte.ferme


def test_aucun_navigateur_option_indisponible():
    faux = FauxPlaywright(echecs={"chrome", "msedge", "chromium"})
    nav = _navigateur_avec(faux)
    with pytest.raises(secu.ErreurPage, match="option indisponible"):
        asyncio.run(nav._demarrer())
    assert faux.essais == ["chrome", "msedge", "chromium"]
    assert not os.path.exists(faux.profils[-1])


def test_ecran_protocole_front_controle_et_stats(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        client = ClientWS(s.service.port)
        client.lire_frame()
        # Forme de l'agent écran : type controle, palier_max ou null.
        client.envoyer(0x1, json.dumps(
            {"type": "controle", "palier_max": "640x360"}).encode())
        opcode, charge = client.lire_frame()
        assert json.loads(charge.decode())["palier"] == "640x360"
        client.envoyer(0x1, json.dumps(
            {"type": "controle", "palier_max": None}).encode())
        client.lire_frame()
        assert s.service.regulateur.palier_max == 3
        # Stats du front acceptées sans casser le flux.
        client.envoyer(0x1, json.dumps(
            {"type": "stats", "fps": 29.5, "retard_ms": 42,
             "jetees": 1, "palier_max": None}).encode())
        client.lire_frame()
        assert s.service.regulateur._stats_client[1] == 29.5
        # Accusé surnuméraire (le front accuse aussi les frames
        # texte) : ne compte pas comme image livrée.
        avant = s.service.regulateur.livrees
        client.envoyer(0x2, b"\x01")
        time.sleep(0.15)
        assert s.service.regulateur.livrees == avant
        client.fermer()


def test_texte_d_abord_puis_suite_par_defiler():
    elements = [{"n": i, "genre": "lien", "libelle": f"Menu {i}", "href": "https://a.test/" + "x" * 90}
                for i in range(1, 100)] + [{"n": 100, "genre": "champ", "libelle": "Rechercher"}]
    page = {"titre": "Long", "url": "https://a.test/", "texte": "mot " * 3000, "elements": elements}
    parties = svc.decouper_texte(page["texte"])
    assert len(parties) == 3 and sum(p.count("mot") for p in parties) == 3000
    for i in range(3):
        rendu = svc.formater_page(page, partie=i)
        assert f"partie {i + 1} sur 3" in rendu and parties[i] in rendu and len(rendu) <= 5500
        assert "[100] champ : Rechercher" in rendu      # le champ avant les menus
        assert ("page.py defiler" in rendu) == (i < 2)
    assert "partie" not in svc.formater_page({"titre": "Vide", "elements": []})


# ── lot 14d-bis : voir naviguer en direct ───────────────────────────────────
class CollecteurEcran:
    """Lit les frames du WebSocket écran dans un fil, accuse chaque
    image (un octet) et garde les messages texte JSON."""

    def __init__(self, client):
        self.client = client
        self.messages = []
        self.images = 0
        self._stop = threading.Event()
        self._fil = threading.Thread(target=self._lire, daemon=True)

    def __enter__(self):
        self._fil.start()
        return self

    def __exit__(self, *_):
        self._stop.set()
        self._fil.join(timeout=3)

    def _lire(self):
        while not self._stop.is_set():
            try:
                opcode, charge = self.client.lire_frame(delai=0.3)
            except (socket.timeout, TimeoutError):
                continue
            except Exception:
                return
            if opcode == 0x2:
                self.images += 1
                try:
                    self.client.envoyer(0x2, b"\x01")
                except Exception:
                    return
            elif opcode == 0x1:
                try:
                    self.messages.append(json.loads(charge.decode()))
                except ValueError:
                    pass

    def types(self, depuis=0):
        return [m["type"] for m in self.messages[depuis:]
                if m.get("type") in ("adresse", "curseur", "clic")]

    def attendre(self, condition, delai=5):
        limite = time.time() + delai
        while time.time() < limite:
            if condition(self.messages):
                return True
            time.sleep(0.02)
        return condition(self.messages)


def test_adresse_affichee_sans_parametres():
    assert svc.adresse_affichee(
        "https://fr.wikipedia.org/wiki/S%C3%A9n%C3%A9gal?x=1#y") == \
        "fr.wikipedia.org/wiki/Sénégal"
    assert svc.adresse_affichee(
        "https://exemple.com/chemin?token=secret#frag") == \
        "exemple.com/chemin"
    assert svc.adresse_affichee("https://exemple.com/") == "exemple.com"
    assert svc.adresse_affichee("https://exemple.com:8443/a") == \
        "exemple.com:8443/a"
    longue = svc.adresse_affichee("https://exemple.com/" + "a" * 300)
    assert len(longue) == 200 and "?" not in longue
    assert svc.adresse_affichee("about:blank") == ""
    assert svc.adresse_affichee("") == ""


def test_ecran_messages_ordre_et_valeur_jamais_envoyee(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        client = ClientWS(s.service.port)
        assert client.statut == 101
        with CollecteurEcran(client) as ecran:
            _c, corps = s.action({"action": "ouvrir",
                                  "url": "https://exemple.com/"})
            assert corps["ok"]
            _c, corps = s.action({"action": "remplir", "numero": 2,
                                  "texte": "valeur-a-ne-pas-montrer"})
            assert corps["ok"]
            _c, corps = s.action({"action": "cliquer", "cible": "5"})
            assert corps["ok"]
            _c, corps = s.action({"action": "defiler"})
            assert corps["ok"]
            assert ecran.attendre(
                lambda ms: ecran.types() == ["adresse", "curseur", "clic",
                                             "curseur", "clic"])
            adresses = [m for m in ecran.messages
                        if m.get("type") == "adresse"]
            assert adresses == [{"type": "adresse",
                                 "url": "exemple.com"}]
            curseurs = [m for m in ecran.messages
                        if m.get("type") == "curseur"]
            assert all(0 <= m["x"] <= 1 and 0 <= m["y"] <= 1
                       and m["ms"] > 0 for m in curseurs)
            # La valeur tapée ne part jamais vers l'écran.
            assert "valeur-a-ne-pas-montrer" not in json.dumps(
                ecran.messages)
            # Ordre réel : adresse avant chargement, taper après le
            # trajet, défilement doux (pas le saut).
            assert s.navigateur.journal == ["ouvrir", "taper", "cliquer",
                                            "defiler_doux"]
            assert ("descente", 0.9, 600) in s.navigateur.animations
        client.fermer()


def _sequence_actions(s):
    debut = time.monotonic()
    assert s.action({"action": "ouvrir",
                     "url": "https://exemple.com/"})[1]["ok"]
    assert s.action({"action": "remplir", "numero": 2,
                     "texte": "bonjour"})[1]["ok"]
    assert s.action({"action": "cliquer", "cible": "5"})[1]["ok"]
    assert s.action({"action": "defiler"})[1]["ok"]
    return time.monotonic() - debut


def test_sans_ecran_aucune_attente_ajoutee(tmp_path):
    # Point 3 du brief : mesure avant (sans écran) et après (avec).
    with ServiceEnThread(tmp_path) as s:
        sans_ecran = _sequence_actions(s)
        assert s.navigateur.animations == []    # aucune animation
        assert s.navigateur.journal == ["ouvrir", "remplir", "cliquer",
                                        "defiler"]
    with ServiceEnThread(tmp_path) as s:
        client = ClientWS(s.service.port)
        with CollecteurEcran(client):
            avec_ecran = _sequence_actions(s)
        client.fermer()
    print(f"\n[point 3] 4 actions sans écran : {sans_ecran * 1000:.0f} ms ; "
          f"avec écran : {avec_ecran * 1000:.0f} ms")
    assert sans_ecran < 0.3
    assert avec_ecran > sans_ecran + 1.0        # l'animation se voit


def test_token_secret_nulle_part(tmp_path, caplog):
    url = "https://exemple.com/chemin?token=secret#fragment"
    pages = {url: page_exemple()}
    with ServiceEnThread(tmp_path, FauxNavigateur(pages)) as s:
        client = ClientWS(s.service.port)
        with CollecteurEcran(client) as ecran:
            _c, corps = s.action({"action": "ouvrir", "url": url})
            assert corps["ok"]
            assert ecran.attendre(
                lambda ms: any(m.get("type") == "adresse" for m in ms))
            assert "secret" not in json.dumps(ecran.messages)
            assert "fragment" not in json.dumps(ecran.messages)
            adresses = [m["url"] for m in ecran.messages
                        if m.get("type") == "adresse"]
            assert adresses == ["exemple.com/chemin"]
        client.fermer()
    assert "secret" not in caplog.text          # ni dans les journaux


def test_mot_de_passe_refus_sans_aucun_message(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        client = ClientWS(s.service.port)
        with CollecteurEcran(client) as ecran:
            assert s.action({"action": "ouvrir",
                             "url": "https://exemple.com/"})[1]["ok"]
            assert ecran.attendre(
                lambda ms: ecran.types() == ["adresse"])
            depart = len(ecran.messages)
            for numero in (3, 4):               # mot de passe, carte
                _c, corps = s.action({"action": "remplir",
                                      "numero": numero,
                                      "texte": "ne-pas-taper"})
                assert not corps["ok"] and "refusé" in corps["texte"]
            time.sleep(0.3)
            assert ecran.types(depart) == []    # ni curseur, ni clic
            assert s.navigateur.remplis == []
            assert not any(a[0] == "taper"
                           for a in s.navigateur.animations)
        client.fermer()


def test_stop_coupe_animation_vite(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        client = ClientWS(s.service.port)
        with CollecteurEcran(client) as ecran:
            # Arrêter pendant l'écriture de l'adresse (500 ms).
            resultat = {}
            fil = threading.Thread(target=lambda: resultat.update(
                corps=s.action({"action": "ouvrir",
                                "url": "https://exemple.com/"})[1]))
            fil.start()
            assert ecran.attendre(
                lambda ms: any(m.get("type") == "adresse" for m in ms))
            debut = time.monotonic()
            _c, corps = s.action({"action": "stop"})
            duree_stop = time.monotonic() - debut
            fil.join(timeout=5)
            assert corps["ok"] and not resultat["corps"]["ok"]
            assert duree_stop < 0.3, duree_stop
            # Arrêter pendant le trajet du curseur (400 ms) : le clic
            # réel n'a pas lieu.
            assert s.action({"action": "ouvrir",
                             "url": "https://exemple.com/"})[1]["ok"]
            depart = len(ecran.messages)
            resultat.clear()
            fil = threading.Thread(target=lambda: resultat.update(
                corps=s.action({"action": "cliquer", "cible": "5"})[1]))
            fil.start()
            assert ecran.attendre(
                lambda ms: "curseur" in ecran.types(depart))
            debut = time.monotonic()
            _c, corps = s.action({"action": "stop"})
            duree_stop = time.monotonic() - debut
            fil.join(timeout=5)
            assert corps["ok"] and not resultat["corps"]["ok"]
            assert duree_stop < 0.3, duree_stop
            assert s.navigateur.clics == []
            print(f"\n[point 6] stop pendant trajet : "
                  f"{duree_stop * 1000:.0f} ms")
        client.fermer()


# ── lot 14d-bis, vrai Chromium (même injection que page_reel_test) ─────────
def _chrome_test():
    chrome = os.environ.get("MAREXGEN_PAGE_TEST_CHROME", "")
    if not chrome or not os.path.exists(chrome):
        pytest.skip("MAREXGEN_PAGE_TEST_CHROME non défini")
    pytest.importorskip("playwright")
    arguments = os.environ.get("MAREXGEN_PAGE_TEST_ARGS", "").split()
    return chrome, arguments


def _servir_pages(pages):
    async def servir(route):
        from urllib.parse import urlsplit
        morceaux = urlsplit(route.request.url)
        if morceaux.hostname != "exemple.test":
            await route.fallback()      # vers l'interception sécurité
        elif morceaux.path in pages:
            await route.fulfill(status=200, content_type="text/html",
                                body=pages[morceaux.path])
        else:
            await route.fulfill(status=404, body="absent")
    return servir


PAGES_REELLES = {
    "/": """<html><head><title>Accueil</title></head><body>
      <h1>Bonjour</h1>
      <label>Recherche <input name="q" type="search"></label>
      <button onclick="location.href='/resultats'">Rechercher</button>
      <div style="height:2600px"></div><p>Bas de page</p>
      </body></html>""",
    "/resultats": """<html><head><title>Résultats</title></head><body>
      <h1>Résultats</h1>
      <button id="valider" style="position:absolute;left:300px;top:200px;
        width:160px;height:48px">Valider</button>
      <div style="height:2600px"></div>
      <script>
        document.getElementById('valider').addEventListener('click', e => {
          const r = e.currentTarget.getBoundingClientRect();
          window.__clic = {x: e.clientX, y: e.clientY,
                           cx: r.left + r.width / 2,
                           cy: r.top + r.height / 2};
        });
      </script></body></html>""",
}


def test_reel_ecran_connecte_ordre_et_clic_centre(tmp_path):
    """Point 1 : vrai Chromium, écran WebSocket connecté, ouvrir /
    remplir / cliquer / défiler, ordre des messages, clic < 5 px."""
    chrome, arguments = _chrome_test()
    navigateur = svc.NavigateurPlaywright(
        executable_test=chrome, arguments_test=arguments)
    with ServiceEnThread(tmp_path, navigateur) as s:
        asyncio.run_coroutine_threadsafe(
            navigateur._demarrer(), s.boucle).result(timeout=15)
        asyncio.run_coroutine_threadsafe(
            navigateur._contexte.route("**/*", _servir_pages(PAGES_REELLES)),
            s.boucle).result(timeout=5)

        def evaluer(js):
            return asyncio.run_coroutine_threadsafe(
                navigateur._page.evaluate(js), s.boucle).result(timeout=5)

        client = ClientWS(s.service.port)
        assert client.statut == 101
        with CollecteurEcran(client) as ecran:
            _c, corps = s.action({"action": "ouvrir",
                                  "url": "https://exemple.test/"})
            assert corps["ok"], corps["texte"]
            assert evaluer("scrollY") > 100     # descente douce faite
            champ = next(e for e in corps["elements"]
                         if e.get("nom") == "q")
            _c, corps = s.action({"action": "remplir",
                                  "numero": champ["n"],
                                  "texte": "Sénégal"})
            assert corps["ok"], corps["texte"]
            assert evaluer(
                "document.querySelector('input[name=q]').value") == "Sénégal"
            _c, corps = s.action({"action": "cliquer",
                                  "cible": "Rechercher"})
            assert corps["ok"], corps["texte"]
            avant = evaluer("scrollY")
            _c, corps = s.action({"action": "defiler"})
            assert corps["ok"], corps["texte"]
            assert evaluer("scrollY") > avant   # défilement doux réel
            _c, corps = s.action({"action": "cliquer",
                                  "cible": "Valider"})
            assert corps["ok"], corps["texte"]
            clic = evaluer("window.__clic")
            assert clic, "le bouton n'a pas reçu le clic"
            ecart = ((clic["x"] - clic["cx"]) ** 2
                     + (clic["y"] - clic["cy"]) ** 2) ** 0.5
            assert ecart < 5, ecart
            assert ecran.attendre(lambda ms: ecran.types() == [
                "adresse",                    # ouvrir
                "curseur", "clic",            # remplir
                "curseur", "clic", "adresse",  # cliquer -> /resultats
                "curseur", "clic"])           # cliquer Valider
            adresses = [m["url"] for m in ecran.messages
                        if m.get("type") == "adresse"]
            assert adresses == ["exemple.test", "exemple.test/resultats"]
            assert "Sénégal" not in json.dumps(ecran.messages)
            assert ecran.images > 0           # la vidéo a coulé
        client.fermer()


class EcrivainCollecte:
    """Écrivain WebSocket factice : garde les frames texte du service
    (écran connecté simulé, pour les scénarios point 2/6 en asyncio)."""

    def __init__(self):
        self.tampon = b""
        self.messages = []

    def write(self, donnees):
        self.tampon += donnees
        while True:
            frame, reste = svc._lire_frame_ws(self.tampon)
            if frame is None:
                break
            self.tampon = reste
            opcode, charge = frame
            if opcode == 0x1:
                self.messages.append(json.loads(charge.decode()))

    async def drain(self):
        pass

    def close(self):
        pass

    def types(self):
        return [m["type"] for m in self.messages
                if m.get("type") in ("adresse", "curseur", "clic")]


PAGES_POINT2 = {
    "/champ": """<html><head><title>Champ</title></head><body>
      <label>Texte <input name="t" type="text" value="ancien"></label>
      </body></html>""",
    "/": """<html><head><title>Longue</title></head><body>
      <div style="height:2400px"></div>
      <button id="bas" style="width:160px;height:48px">En bas</button>
      <script>
        document.getElementById('bas').addEventListener('click', e => {
          const r = e.currentTarget.getBoundingClientRect();
          window.__clic = {x: e.clientX, y: e.clientY,
                           cx: r.left + r.width / 2,
                           cy: r.top + r.height / 2};
        });
      </script></body></html>""",
    "/bouge": """<html><head><title>Bouge</title></head><body>
      <button id="mobile" style="position:absolute;left:100px;top:150px;
        width:160px;height:48px">Mobile</button>
      <script>
        const b = document.getElementById('mobile');
        let pas = 0;
        const minuteur = setInterval(() => {
          pas += 1;
          b.style.left = (100 + pas * 4) + 'px';
          if (pas >= 40) clearInterval(minuteur);
        }, 50);
        b.addEventListener('click', e => {
          const r = e.currentTarget.getBoundingClientRect();
          window.__clic = {x: e.clientX, y: e.clientY,
                           cx: r.left + r.width / 2,
                           cy: r.top + r.height / 2};
        });
      </script></body></html>""",
}


def test_reel_hors_ecran_bouge_remplacee_stop(tmp_path):
    """Point 2 : bouton hors écran, bouton qui bouge, page remplacée
    pendant le trajet. Point 6 : Arrêter pendant un défilement."""
    chrome, arguments = _chrome_test()
    navigateur = svc.NavigateurPlaywright(
        executable_test=chrome, arguments_test=arguments)
    service = svc.ServicePage(
        "jeton", donnees=str(tmp_path), navigateur=navigateur,
        resolveur=lambda h: ["8.8.8.8"])
    ecrivain = EcrivainCollecte()

    async def scenario():
        await navigateur._demarrer()
        await navigateur._contexte.route(
            "**/*", _servir_pages(PAGES_POINT2))
        service.client_ecran = svc.ClientEcran(ecrivain)
        service._boucle = asyncio.get_running_loop()
        page = navigateur._page

        # Bouton hors de l'écran : amené en douceur, clic au centre.
        resultat = await service._executer(
            "ouvrir", {"url": "https://exemple.test/"})
        assert resultat["ok"], resultat["texte"]
        resultat = await service._executer("cliquer", {"cible": "En bas"})
        assert resultat["ok"], resultat["texte"]
        clic = await page.evaluate("window.__clic")
        assert clic and abs(clic["x"] - clic["cx"]) < 5
        assert abs(clic["y"] - clic["cy"]) < 5
        curseurs = [m for m in ecrivain.messages
                    if m.get("type") == "curseur"]
        assert curseurs and 0 <= curseurs[-1]["y"] <= 1

        # Bouton qui bouge pendant le trajet : position recalculée.
        resultat = await service._executer(
            "ouvrir", {"url": "https://exemple.test/bouge"})
        assert resultat["ok"], resultat["texte"]
        resultat = await service._executer("cliquer", {"cible": "Mobile"})
        assert resultat["ok"], resultat["texte"]
        clic = await page.evaluate("window.__clic")
        assert clic and abs(clic["x"] - clic["cx"]) < 5, clic
        assert abs(clic["y"] - clic["cy"]) < 5, clic

        # Page remplacée pendant le trajet du curseur.
        resultat = await service._executer(
            "ouvrir", {"url": "https://exemple.test/bouge"})
        assert resultat["ok"], resultat["texte"]
        tache = asyncio.ensure_future(
            service._executer("cliquer", {"cible": "Mobile"}))
        await asyncio.sleep(0.25)       # trajet en cours (400 ms)
        await page.evaluate(
            """() => { document.body.innerHTML =
              '<button id="neuf" style="position:absolute;left:500px;'
              + 'top:300px;width:160px;height:48px">Mobile</button>';
              document.getElementById('neuf').onclick =
                () => { window.__neuf = true; }; }""")
        resultat = await tache
        assert resultat["ok"], resultat["texte"]
        assert await page.evaluate("window.__neuf === true")

        # Frappe longue (> 60 caractères) : début lettre par lettre,
        # fin d'un coup, valeur finale exacte, budget tenu.
        resultat = await service._executer(
            "ouvrir", {"url": "https://exemple.test/champ"})
        assert resultat["ok"], resultat["texte"]
        champ = next(e for e in resultat["elements"]
                     if e.get("nom") == "t")
        valeur = "x" * 50 + " éè-0123456789 " + "y" * 40
        debut = time.monotonic()
        resultat = await service._executer(
            "remplir", {"numero": champ["n"], "texte": valeur})
        duree = time.monotonic() - debut
        assert resultat["ok"], resultat["texte"]
        assert await page.evaluate(
            "document.querySelector('input[name=t]').value") == valeur
        assert duree < 2.0, duree
        assert valeur not in json.dumps(ecrivain.messages)

        # Arrêter pendant un défilement doux : coupé en < 300 ms,
        # la page ne continue pas jusqu'à la cible.
        resultat = await service._executer(
            "ouvrir", {"url": "https://exemple.test/"})
        assert resultat["ok"], resultat["texte"]
        service.tache_action = asyncio.ensure_future(
            service._executer("defiler", {}))
        await asyncio.sleep(0.15)
        debut = time.monotonic()
        reponse = await service._action_stop()
        duree = time.monotonic() - debut
        assert reponse["ok"] and duree < 0.3, duree
        try:
            await service.tache_action
        except asyncio.CancelledError:
            pass
        y1 = await page.evaluate("scrollY")
        await asyncio.sleep(0.5)
        y2 = await page.evaluate("scrollY")
        assert abs(y2 - y1) < 5, (y1, y2)   # animation bien coupée
        print(f"\n[point 6 réel] stop pendant défilement : "
              f"{duree * 1000:.0f} ms, scroll figé à {y2:.0f} px")

    async def avec_fermeture():
        try:
            await scenario()
        finally:
            await navigateur.fermer()

    asyncio.run(avec_fermeture())


def test_animation_impossible_action_reussit_quand_meme(tmp_path):
    navigateur = FauxNavigateur()
    navigateur.positions_absentes = {5}   # élément introuvable à l'écran
    with ServiceEnThread(tmp_path, navigateur) as s:
        client = ClientWS(s.service.port)
        with CollecteurEcran(client) as ecran:
            assert s.action({"action": "ouvrir",
                             "url": "https://exemple.com/"})[1]["ok"]
            _c, corps = s.action({"action": "cliquer", "cible": "5"})
            assert corps["ok"]            # l'action passe sans curseur
            assert navigateur.clics == [5]
            assert "clic" not in ecran.types()
        client.fermer()


def test_regulateur_page_immobile_entre_deux_defilements_garde_la_nettete():
    horloge = Horloge()
    reg = svc.RegulateurEcran(horloge=horloge)
    for _ in range(5):
        for _ in range(18):                 # 0,6 s de défilement à 30 img/s
            horloge.t += 1 / 30
            reg.image_livree(5)
            assert reg.evaluer() is None
        for _ in range(10):                 # 1 s sans image, évaluée
            horloge.t += 0.1
            reg.stats_client(8, 5, 0)
            assert reg.evaluer() is None
    assert reg.palier == svc.PALIER_DEPART


def _service_ecran(tmp_path, nav):
    s = svc.ServicePage("j", donnees=str(tmp_path), navigateur=nav,
                        resolveur=lambda h: ["93.184.216.34"])
    s.messages = []

    async def envoyer(donnees):
        s.messages.append(donnees)
    s._envoyer_texte_ecran = envoyer
    return s


def test_page_renumerotee_jamais_un_autre_bouton(tmp_path):
    def page(*libelles):
        return {"titre": "T", "url": "https://exemple.com/", "texte": "x",
                "elements": [{"n": i + 1, "genre": "bouton", "libelle": l}
                             for i, l in enumerate(libelles)]}

    class Nav(FauxNavigateur):
        lectures = [page("Voir", "Suite"), page("Supprimer", "Voir")]

        async def instantane(self):
            return self.lectures.pop(0)

        async def position_element(self, numero, amener=False):
            return None                     # page remplacée

    async def essai():
        nav = Nav()
        s = _service_ecran(tmp_path, nav)
        s.client_ecran = object()
        with pytest.raises(svc.ErreurPage, match="a changé"):
            await s._faire("cliquer", {"cible": "1"})
        assert nav.clics == [] and not [m for m in s.messages if m["type"] == "clic"]
    asyncio.run(essai())


def test_premier_ouvrir_descend_si_l_ecran_arrive_pendant_le_chargement(tmp_path):
    descentes = []

    class Nav(FauxNavigateur):
        async def ouvrir(self, url):
            service.client_ecran = object()
            return await super().ouvrir(url)

        async def descente_douce(self, *a):
            descentes.append(1)

    service = _service_ecran(tmp_path, Nav())
    asyncio.run(service._faire("ouvrir", {"url": "https://exemple.com/"}))
    assert descentes == [1]
    assert [m["url"] for m in service.messages if m["type"] == "adresse"] == ["exemple.com"]


def test_adresse_parametres_encodes_et_caracteres_invisibles():
    assert svc.adresse_affichee("https://a.test/p%3Ftoken=secret") == "a.test/p"
    assert svc.adresse_affichee("https://a.test/a%E2%80%AEb") == "a.test/ab"


def test_commande_chercher_accueil_puis_recherche(monkeypatch):
    import page
    import sites
    demandes = []
    monkeypatch.setattr(sites, "_sans_fenetre", lambda url: "google" not in url)

    def demander(d):
        demandes.append(d)
        return {"ok": d["action"] == "ouvrir" or trouve, "texte": "x"}
    monkeypatch.setattr(page, "demander", demander)
    trouve = True
    assert page.chercher("wikipedia", "Yamoussoukro")["ok"]
    assert [d["action"] for d in demandes] == ["ouvrir", "rechercher"]
    assert demandes[0]["url"] == "https://fr.wikipedia.org/"
    trouve = False                      # champ caché : adresse connue
    demandes.clear()
    assert page.chercher("ldlc", "écran")["ok"]
    assert demandes[-1]["url"].startswith("https://www.ldlc.com/recherche/")
    demandes.clear()                    # site connecté : jamais sans fenêtre
    assert page.chercher("google", "x")["texte"].startswith(svc.secu.PREFIXE_REFUS_SITE)
    assert demandes == []


def test_chercher_autorise_seulement_site_public():
    import bridge_autorisations as ba
    assert ba._page_mots_valides(["chercher", "wikipedia", "Yamoussoukro"])
    assert ba._page_mots_valides(["chercher", "voomstore.ci", "écran"])
    for mauvais in (["chercher", "192.168.1.1", "x"], ["chercher", "localhost", "x"],
                    ["chercher", "wikipedia", " "], ["chercher", "wikipedia"],
                    ["chercher", "http://a:b@site.ci", "x"]):
        assert not ba._page_mots_valides(mauvais)
