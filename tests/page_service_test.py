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

    def url_actuelle(self):
        return self.url

    def _page(self):
        return self.pages[self.url]

    async def ouvrir(self, url):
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
        self.clics.append(numero)
        element = next(e for e in self._page()["elements"]
                       if e["n"] == numero)
        if element.get("href") in self.pages:
            self.historique.append(self.url)
            self.url = element["href"]
            self.dernier_statut = self._page()["statut"]

    async def remplir(self, numero, texte):
        self.remplis.append((numero, texte))

    async def defiler(self):
        pass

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
