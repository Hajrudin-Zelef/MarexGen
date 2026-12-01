"""Tests de la boucle IPC du pont MarexGen (``bridge.boucle``).

Chaque test pilote la boucle réelle dans un thread annexe avec lecteur/écrivain
injectés : commandes poussées dans une file, événements collectés dans une liste.
Le faux ``interpreter`` tient le rôle d'open-interpreter (absent de cette machine).
"""

import _thread
import queue
import sys
import threading
import time
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import agent_chat
from bridge_sessions import Sessions
from cryptography.fernet import InvalidToken
from bridge import boucle


# ═════════════════════════════════════════════════════════════════
#  Faux et harnais
# ═════════════════════════════════════════════════════════════════
def chunks_message(texte):
    """Chunks d'un tour simple : un bloc message complet."""
    return [
        {"type": "message", "role": "assistant", "start": True},
        {"type": "message", "role": "assistant", "content": texte},
        {"type": "message", "role": "assistant", "end": True},
    ]


class FauxInterpreter:
    """Faux open-interpreter : ``.messages`` + ``.chat`` qui yield des chunks dict."""

    def __init__(self, chunks_pour=None, retenir=None):
        self.messages = []
        self.system_message = ""          # présent sur le vrai open-interpreter
        self.chunks_pour = chunks_pour or {}
        self.retenir = retenir or {}      # texte → event : bloque le chat (tour en cours)
        self.journal = []
        self.en_cours = 0
        self.max_parallele = 0

    def chat(self, texte, display=False, stream=True):
        self.messages.append({"role": "user", "type": "message", "content": texte})
        self.journal.append(("debut", texte))
        self.en_cours += 1
        self.max_parallele = max(self.max_parallele, self.en_cours)
        try:
            blocage = self.retenir.get(texte)
            if blocage is not None:
                blocage.wait(timeout=5.0)     # le tour reste en cours jusqu'au set()
            for ch in self.chunks_pour.get(texte, chunks_message(f"réponse à {texte}")):
                yield ch
            self.messages.append({"role": "assistant", "type": "message",
                                  "content": f"réponse à {texte}"})
        finally:
            self.en_cours -= 1
            self.journal.append(("fin", texte))


class FauxInterpreterStop(FauxInterpreter):
    """Tour qui écrit du code puis bloque : simule une génération interrompue.

    ``relacher`` est posé par le double enregistrement de ``_thread.interrupt_main``
    (ce que le vrai signal ferait : réveiller le tour bloqué dans le thread principal).
    """

    def __init__(self, relacher):
        super().__init__()
        self.relacher = relacher
        self.code_ferme = threading.Event()

    def chat(self, texte, display=False, stream=True):
        self.messages.append({"role": "user", "type": "message", "content": texte})
        self.journal.append(("debut", texte))
        try:
            yield {"type": "code", "format": "python", "start": True}
            yield {"type": "code", "format": "python", "content": "print('x')"}
            yield {"type": "code", "format": "python", "end": True}
            self.code_ferme.set()          # à partir d'ici : etat.phase == "exec"
            self.relacher.wait(timeout=5.0)
            raise KeyboardInterrupt        # ce que _thread.interrupt_main() produit
        finally:
            self.journal.append(("fin", texte))


def slots_faux(labels=("a-mini", "b-midi", "c-maxi")):
    """Slots réels de agent_chat avec fenêtre pré-posée (pas de litellm ici)."""
    slots = [agent_chat.Slot(l, "x/" + l, "Faux", "cle") for l in labels]
    for slot in slots:
        slot.fenetre = 100000
    return slots


def chargeur_faux(bon="op"):
    """Faux load_coffre : lève InvalidToken si le mot de passe est faux."""
    def charger(mot_de_passe):
        if mot_de_passe != bon:
            raise InvalidToken()
        return {"app_password": "app", "deepseek_api_key": "sk-test"}
    return charger


class Pont:
    """Harnais : boucle dans un thread, commandes par file, événements listés."""

    def __init__(self, dossier_sessions, **surcharge):
        self.emis = []
        self.verrou = threading.Lock()
        self.file = queue.Queue()
        self.injection = {
            "load_coffre": chargeur_faux(),
            "interpreter": FauxInterpreter(),
            "slots": slots_faux(),
            "sessions": Sessions(str(dossier_sessions)),
            "configurer": False,          # configurer_interpreter exige open-interpreter
        }
        self.injection.update(surcharge)
        self.fil = None

    def demarrer(self):
        self.fil = threading.Thread(
            target=lambda: boucle(self.lecteur, self.ecrivain, self.injection),
            daemon=True, name="pont-harnais")
        self.fil.start()
        return self

    def lecteur(self):
        return self.file.get()

    def ecrivain(self, evenement):
        with self.verrou:
            self.emis.append(evenement)

    def push(self, commande):
        self.file.put(commande)

    def interpreter(self):
        return self.injection["interpreter"]

    def evenements(self):
        with self.verrou:
            return list(self.emis)

    def attendre(self, predicat, message="événement attendu", timeout=5.0, depuis=0):
        """1er événement vérifiant `predicat` émis après l'index `depuis` → (event, index)."""
        echeance = time.monotonic() + timeout
        while time.monotonic() < echeance:
            with self.verrou:
                for i in range(depuis, len(self.emis)):
                    if predicat(self.emis[i]):
                        return self.emis[i], i
            time.sleep(0.005)
        pytest.fail(f"timeout : {message}")

    def reponse(self, cid, timeout=5.0):
        return self.attendre(lambda ev: ev.get("id") == cid, f"réponse {cid}",
                             timeout=timeout)[0]

    def nom(self, nom, depuis=0, **filtres):
        def predicat(evenement):
            if evenement.get("name") != nom:
                return False
            return all(evenement.get(cle) == valeur for cle, valeur in filtres.items())
        return self.attendre(predicat, f"événement {nom} {filtres or ''}",
                             depuis=depuis)[0]

    def fermer(self):
        if self.fil is None:
            return
        self.file.put(None)               # EOF : la boucle s'arrête après le tour en cours
        self.fil.join(timeout=5.0)
        mort = not self.fil.is_alive()
        self.fil = None
        assert mort, "la boucle ne s'est pas terminée après EOF"


@pytest.fixture
def pont(tmp_path):
    fabriques = []

    def fabriquer(**surcharge):
        p = Pont(tmp_path / "sessions", **surcharge).demarrer()
        fabriques.append(p)
        return p

    yield fabriquer
    for p in fabriques:
        p.fermer()


def authentifier(p, cid, mot_de_passe="op"):
    p.push({"name": "authenticate", "id": cid, "password": mot_de_passe})
    reponse = p.reponse(cid)
    assert reponse["name"] == "auth_ok"
    return reponse


def compte(p, nom):
    return sum(1 for ev in p.evenements() if ev.get("name") == nom)


# ═════════════════════════════════════════════════════════════════
#  (a) auth
# ═════════════════════════════════════════════════════════════════
def test_a_auth_erreur_puis_ok_et_pas_de_tour_sans_auth(pont):
    p = pont()

    # pas de tour sans authentification
    p.push({"name": "send", "id": 10, "texte": "bonjour"})
    assert p.reponse(10)["name"] == "erreur"

    # mauvais mot de passe : le faux coffre lève InvalidToken → auth_erreur
    p.push({"name": "authenticate", "id": 11, "password": "faux"})
    assert p.reponse(11)["name"] == "auth_erreur"
    p.push({"name": "send", "id": 12, "texte": "bonjour"})
    assert p.reponse(12)["name"] == "erreur"

    assert compte(p, "tour_debut") == 0

    # bon mot de passe → auth_ok, et un tour devient possible
    p.push({"name": "authenticate", "id": 13, "password": "op"})
    assert p.reponse(13)["name"] == "auth_ok"
    p.push({"name": "send", "id": 14, "texte": "bonjour"})
    assert p.reponse(14)["name"] == "ok"
    p.nom("tour_fin")


# ═════════════════════════════════════════════════════════════════
#  (b) tour
# ═════════════════════════════════════════════════════════════════
def test_b_tour_emet_tour_debut_deltas_tour_fin(pont, capsys):
    faux = FauxInterpreter({"bonjour": [
        {"type": "message", "role": "assistant", "start": True},
        {"type": "message", "role": "assistant", "content": "Bonjour "},
        {"type": "message", "role": "assistant", "content": "le monde"},
        {"type": "message", "role": "assistant", "end": True},
    ]})
    p = pont(interpreter=faux)
    authentifier(p, 1)

    p.push({"name": "send", "id": 2, "texte": "bonjour"})
    assert p.reponse(2)["name"] == "ok"

    _, i_debut = p.attendre(lambda ev: ev.get("name") == "tour_debut", "tour_debut")
    fin, i_fin = p.attendre(lambda ev: ev.get("name") == "tour_fin", "tour_fin")
    assert i_debut < i_fin
    assert isinstance(fin["meta"], dict)
    assert fin["meta"]["repondu"] is True

    # le faux .chat a été appelé exactement comme executer_tour l'appelle
    assert faux.journal == [("debut", "bonjour"), ("fin", "bonjour")]
    assert faux.max_parallele == 1

    # les chunks du flux apparaissent en texte_delta (throttlés, sans perte)
    deltas = [ev["texte"] for ev in p.evenements() if ev.get("name") == "texte_delta"]
    assert "".join(deltas) == "Bonjour le monde"

    capte = capsys.readouterr()
    assert capte.out == ""
    assert capte.err == ""


# ═════════════════════════════════════════════════════════════════
#  (c) file d'attente — jamais deux tours en parallèle
# ═════════════════════════════════════════════════════════════════
def test_c_second_send_pendant_tour_mis_en_file(pont):
    retenir = threading.Event()
    p = pont(interpreter=FauxInterpreter(retenir={"premier": retenir}))
    faux = p.interpreter()
    authentifier(p, 1)

    p.push({"name": "send", "id": 2, "texte": "premier"})
    p.nom("tour_debut")                   # le tour 1 tourne
    echeance = time.monotonic() + 5.0     # le chat 1 est bien démarré (et bloqué)
    while ("debut", "premier") not in faux.journal and time.monotonic() < echeance:
        time.sleep(0.005)
    assert ("debut", "premier") in faux.journal

    p.push({"name": "send", "id": 3, "texte": "deuxième"})
    rep = p.reponse(3)
    assert rep["name"] == "ok"
    assert rep.get("file") is True        # mis en file, répondu tout de suite

    retenir.set()                         # le tour 1 peut se terminer
    _, i_fin1 = p.attendre(lambda ev: ev.get("name") == "tour_fin", "fin tour 1")
    debut2, i_debut2 = p.attendre(lambda ev: ev.get("name") == "tour_debut",
                                  "tour 2 après fin tour 1", depuis=i_fin1 + 1)
    p.attendre(lambda ev: ev.get("name") == "tour_fin",
               "fin tour 2", depuis=i_debut2 + 1)

    # exécution strictement séquentielle : jamais deux chats en parallèle
    assert faux.journal == [("debut", "premier"), ("fin", "premier"),
                            ("debut", "deuxième"), ("fin", "deuxième")]
    assert faux.max_parallele == 1
    assert sum(1 for ev in p.evenements() if ev.get("file") is True) == 1


# ═════════════════════════════════════════════════════════════════
#  (d) stop — même chemin d'annulation que le Surveillant
# ═════════════════════════════════════════════════════════════════
def test_d_stop_puis_suite_proposee_et_continue(pont, monkeypatch):
    interrompus = []
    relacher = threading.Event()

    def faux_interrupt_main():
        interrompus.append(True)
        relacher.set()                    # ce que le vrai signal ferait au thread principal

    monkeypatch.setattr(_thread, "interrupt_main", faux_interrupt_main)

    faux = FauxInterpreterStop(relacher)
    p = pont(interpreter=faux)
    authentifier(p, 1)

    p.push({"name": "send", "id": 2, "texte": "long"})
    assert p.reponse(2)["name"] == "ok"
    assert faux.code_ferme.wait(timeout=5.0)      # du code est passé → phase "exec"

    p.push({"name": "stop", "id": 3})
    assert p.reponse(3)["name"] == "ok"
    p.nom("suite_proposee")                       # proposer_suite patché : l'UI choisit
    assert interrompus == [True]                  # _thread.interrupt_main() a été appelé

    # le tour est bien bloqué sur la proposition : pas de fin tant que pas de continue
    assert compte(p, "tour_fin") == 0

    p.push({"name": "continue", "id": 4, "valeur": False})
    assert p.reponse(4)["name"] == "ok"
    fin = p.nom("tour_fin")
    assert fin["meta"]["repondu"] is False        # tour avorté : rien dans l'historique
    assert faux.journal.count(("debut", "long")) == 1   # pas de relance du tour


# ═════════════════════════════════════════════════════════════════
#  (e) checkpoint après tour + reprise au démarrage
# ═════════════════════════════════════════════════════════════════
def test_e_checkpoint_apres_tour_et_reprise_au_demarrage(pont):
    p = pont()
    code_avant = agent_chat.SESSION_OPENCODE
    authentifier(p, 1)
    p.push({"name": "send", "id": 2, "texte": "bonjour ma session"})
    p.nom("tour_fin")

    faux1 = p.interpreter()
    store = p.injection["sessions"]
    entrees = store.lister()
    assert len(entrees) == 1
    sauvee = store.lire(entrees[0]["id"])
    assert sauvee["messages"] == faux1.messages
    assert sauvee["historique"] == [{"user": "bonjour ma session",
                                     "agent": "réponse à bonjour ma session"}]
    assert sauvee["session_opencode"] == code_avant
    assert sauvee["titre"] == "bonjour ma session"      # titrage automatique
    p.fermer()

    # relance du pont : la session ouverte est rechargée et signalée à l'UI
    p2 = pont()
    p2.nom("session_chargee", titre="bonjour ma session")
    assert p2.interpreter().messages == sauvee["messages"]
    assert agent_chat.SESSION_OPENCODE == sauvee["session_opencode"]   # §7.8 : réutilisé


# ═════════════════════════════════════════════════════════════════
#  (f) crash pendant un tour
# ═════════════════════════════════════════════════════════════════
def test_f_crash_du_tour_erreur_et_checkpoint_conserve(pont):
    p = pont()
    authentifier(p, 1)
    p.push({"name": "send", "id": 2, "texte": "premier"})
    p.nom("tour_fin")

    store = p.injection["sessions"]
    sid = store.lister()[0]["id"]
    checkpoint = store.lire(sid)
    assert compte(p, "tour_fin") == 1

    original = agent_chat.executer_tour

    def plante(*args, **kwargs):
        raise RuntimeError("boom")

    agent_chat.executer_tour = plante
    try:
        p.push({"name": "send", "id": 3, "texte": "casse"})
        assert p.reponse(3)["name"] == "ok"
        p.attendre(lambda ev: ev.get("name") == "erreur" and ev.get("id") is None
                   and "boom" in str(ev.get("message")), "erreur de crash")
        assert compte(p, "tour_fin") == 1            # pas de tour_fin sur un tour avorté
        assert store.lire(sid)["messages"] == checkpoint["messages"]
    finally:
        agent_chat.executer_tour = original

    # le pont survit au crash : un tour suivant repart normalement
    depuis = len(p.evenements())
    p.push({"name": "send", "id": 4, "texte": "reprise"})
    p.reponse(4)
    p.nom("tour_fin", depuis=depuis)


# ═════════════════════════════════════════════════════════════════
#  (g) sessions / mémoire / contexte / modèles
# ═════════════════════════════════════════════════════════════════
def test_g1_sessions_liste_ouverture_renommage_suppression_nouvelle(pont, tmp_path):
    store = Sessions(str(tmp_path / "sessions"))

    def semer(sid, titre, code):
        s = store.creer()
        s["id"] = sid
        s["titre"] = titre
        s["session_opencode"] = code
        s["messages"] = [{"role": "user", "type": "message", "content": f"contenu {sid}"}]
        s["historique"] = [{"user": f"contenu {sid}", "agent": "ok"}]
        store.sauver(s)

    semer("sess_a", "Session A", "code_a")
    time.sleep(0.02)
    semer("sess_b", "Session B", "code_b")

    p = pont()
    # démarrage : la plus récente est rechargée (SESSION_OPENCODE réutilisé, §7.8)
    p.nom("session_chargee", titre="Session B")
    assert agent_chat.SESSION_OPENCODE == "code_b"
    authentifier(p, 1)

    p.push({"name": "list_sessions", "id": 100})
    rep = p.reponse(100)
    assert rep["name"] == "ok"
    assert {s["id"] for s in rep["sessions"]} == {"sess_a", "sess_b"}

    p.push({"name": "open_session", "id": 101, "session": "sess_a"})
    assert p.reponse(101)["name"] == "ok"
    p.nom("session_chargee", titre="Session A")
    assert p.interpreter().messages == [
        {"role": "user", "type": "message", "content": "contenu sess_a"}]

    # identifiants venant de l'IPC : jamais de chemin (mineure Task 4, possédée ici)
    p.push({"name": "open_session", "id": 102, "session": "../evil"})
    assert p.reponse(102)["name"] == "erreur"
    p.push({"name": "open_session", "id": 103, "session": "sub/dir"})
    assert p.reponse(103)["name"] == "erreur"
    p.push({"name": "open_session", "id": 104, "session": "."})
    assert p.reponse(104)["name"] == "erreur"
    p.push({"name": "open_session", "id": 105, "session": "a\\b"})
    assert p.reponse(105)["name"] == "erreur"

    p.push({"name": "rename_session", "id": 106, "session": "sess_a", "titre": "Nouveau titre"})
    assert p.reponse(106)["name"] == "ok"
    assert store.lire("sess_a")["titre"] == "Nouveau titre"

    p.push({"name": "rename_session", "id": 107, "session": "inconnu", "titre": "x"})
    assert p.reponse(107)["name"] == "erreur"

    p.push({"name": "delete_session", "id": 108, "session": "sess_a"})
    assert p.reponse(108)["name"] == "ok"
    assert {s["id"] for s in store.lister()} == {"sess_b"}

    p.push({"name": "delete_session", "id": 109, "session": "../x"})
    assert p.reponse(109)["name"] == "erreur"

    # nouvelle session : SESSION_OPENCODE régénéré comme le /reset du CLI, messages vidés
    avant = agent_chat.SESSION_OPENCODE
    p.push({"name": "new_session", "id": 110})
    rep = p.reponse(110)
    assert rep["name"] == "ok"
    nouvel = rep["session"]
    assert nouvel not in {s["id"] for s in store.lister()}   # pas encore sur disque
    assert agent_chat.SESSION_OPENCODE != avant              # régénéré comme /reset
    assert p.interpreter().messages == []

    # un tour suivant checkpointe la NOUVELLE session (titre auto inclus)
    depuis = len(p.evenements())
    p.push({"name": "send", "id": 111, "texte": "premier message"})
    p.nom("tour_fin", depuis=depuis)
    sauvee = store.lire(nouvel)
    assert sauvee is not None
    assert sauvee["session_opencode"] == agent_chat.SESSION_OPENCODE
    assert sauvee["historique"][0]["user"] == "premier message"
    assert sauvee["titre"] == "premier message"


def test_g2_memoire_ajouter_lister_supprimer(pont, tmp_path, monkeypatch):
    monkeypatch.setattr(agent_chat, "FICHIER_MEMOIRE", str(tmp_path / "memoire.txt"))
    p = pont()
    authentifier(p, 1)

    p.push({"name": "memory_add", "id": 2, "texte": "aimer les chats"})
    assert p.reponse(2)["ajoute"] is True
    p.push({"name": "memory_add", "id": 3, "texte": "aimer les chats"})
    assert p.reponse(3)["ajoute"] is False           # doublon refusé

    p.push({"name": "memory_list", "id": 4})
    assert p.reponse(4)["items"] == ["aimer les chats"]

    p.push({"name": "memory_delete", "id": 5, "numero": 1})
    assert p.reponse(5)["supprime"] == "aimer les chats"
    p.push({"name": "memory_list", "id": 6})
    assert p.reponse(6)["items"] == []

    p.push({"name": "memory_delete", "id": 7, "numero": 99})
    assert p.reponse(7)["name"] == "erreur"
    p.push({"name": "memory_delete", "id": 8, "numero": "deux"})
    assert p.reponse(8)["name"] == "erreur"


def test_g3_contexte_et_compact(pont, monkeypatch):
    p = pont()
    authentifier(p, 1)
    faux = p.interpreter()
    faux.messages = [
        {"role": "user", "type": "message", "content": "mot " * 300},
        {"role": "assistant", "type": "message", "content": "réponse " * 300},
        {"role": "user", "type": "message", "content": "encore"},
    ]

    p.push({"name": "context_info", "id": 2})
    rep = p.reponse(2)
    assert rep["name"] == "ok"
    attendu = agent_chat.estimer_tokens(faux.messages) + agent_chat.TOKENS_SYSTEME
    assert rep["utilise"] == attendu
    assert rep["fenetre"] == 100000                 # fenêtre du slot, plafonnée
    assert rep["modele"] == "a-mini"
    assert rep["pourcentage"] == 100 * attendu // 100000
    assert rep["plafond"] == agent_chat.CONTEXTE_MAX_UTILISE
    assert rep["seuil"] == agent_chat.SEUIL_COMPACTAGE

    original = agent_chat.maintenance_contexte
    forces = []

    def espion(interpreter, etat, sortie, force=False):
        forces.append(force)
        return original(interpreter, etat, sortie, force=force)

    monkeypatch.setattr(agent_chat, "maintenance_contexte", espion)
    p.push({"name": "compact", "id": 3})
    rep = p.reponse(3)
    assert rep["name"] == "ok"
    assert rep["compacte"] is False                 # rien à compacter avec 3 messages
    assert forces == [True]


def test_g4_set_model_reordonne_comme_modeles(pont):
    p = pont()
    authentifier(p, 1)

    p.push({"name": "set_model", "id": 2, "index": 2})
    rep = p.reponse(2)
    assert rep["name"] == "ok"
    assert rep["modele"] == "c-maxi"
    # même réordonnancement que /modeles du CLI : le choisi passe en tête
    assert [s.label for s in p.injection["slots"]] == ["c-maxi", "a-mini", "b-midi"]

    p.push({"name": "context_info", "id": 3})
    assert p.reponse(3)["modele"] == "c-maxi"

    p.push({"name": "set_model", "id": 4, "index": 9})
    assert p.reponse(4)["name"] == "erreur"
    p.push({"name": "set_model", "id": 5, "index": -1})
    assert p.reponse(5)["name"] == "erreur"
    p.push({"name": "set_model", "id": 6, "index": "abc"})
    assert p.reponse(6)["name"] == "erreur"
