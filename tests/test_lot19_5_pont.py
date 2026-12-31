"""Lot 19-5 partie B : pont, modes, garde, travail long.

Unitaires directs sur Pont (garde, substitution computer.run, report/
reprise, plafond, progrès) + réglages (migration Auto unique) + reprise
transitoire des appels modèle. L'analyse des effets est celle de la
partie A (analyser_bloc) quand elle est présente.
"""
import json
import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import agent_chat  # noqa: E402
import bridge_appels  # noqa: E402
from bridge import CONSIGNE_ACTION_SENSIBLE, Pont  # noqa: E402
from bridge_appels import avec_reprise  # noqa: E402
from bridge_sessions import Sessions  # noqa: E402
from bridge_settings import Parametres, parametres_defaut, valider_parametres  # noqa: E402


class FauxComputer:
    def __init__(self):
        self.executes = []

    # Même contrat qu'open-interpreter 0.4.3 (Terminal.run) : liste, ou
    # générateur avec stream=True.
    def run(self, langage, code, stream=False, display=False):
        self.executes.append((langage, code))
        sortie = [{"type": "console", "format": "active_line", "content": 1},
                  {"type": "console", "format": "output", "content": "fait\n"}]
        return iter(sortie) if stream else sortie[1:]

    def stop(self):
        pass

    def terminate(self):
        pass


@pytest.fixture(autouse=True)
def fichiers_de_l_utilisateur(tmp_path, monkeypatch):
    """a.txt, b.txt et autre.txt existent dans le dossier courant."""
    dossier = tmp_path / "courant"
    dossier.mkdir()
    for nom in ("a.txt", "b.txt", "autre.txt"):
        (dossier / nom).write_text("à moi", encoding="utf-8")
    monkeypatch.chdir(dossier)


def faire_pont(tmp_path, permission="auto", mode="agent", godmode=False):
    emis = []
    computer = FauxComputer()
    interpreter = SimpleNamespace(messages=[], system_message="",
                                  computer=computer)
    pont = Pont(lambda: None, emis.append, {
        "interpreter": interpreter,
        "sessions": Sessions(str(tmp_path / "sessions")),
        "parametres": Parametres(str(tmp_path / "parametres.json")),
        "dossier_app": str(tmp_path / "app"),
        "planificateur": False,
        "configurer": False,
    })
    pont.authentifie = True
    pont.parametres["permission"] = permission
    pont.parametres["mode_agent"] = mode
    pont.mode_tour = mode
    pont.godmode_actif = godmode
    pont.tour_actif = True
    pont.emis = emis
    return pont


def garde_repond(pont, code, langage="python", reponse=None):
    """Appelle la garde ; si une carte s'ouvre, répond `reponse`."""
    resultat = {}

    def tour():
        try:
            pont.garde_ecriture(code, langage)
            resultat["ok"] = True
        except agent_chat.Annule:
            resultat["ok"] = False

    fil = threading.Thread(target=tour, daemon=True)
    fil.start()
    echeance = time.monotonic() + 5
    while fil.is_alive() and time.monotonic() < echeance:
        if reponse is not None and "autorisation_event" in pont.etat_pont:
            pont.commande_autorisation_reponse(
                {"name": "autorisation_reponse", "id": 99, **reponse})
            reponse = None
        time.sleep(0.005)
    fil.join(5)
    assert not fil.is_alive(), "garde bloquée"
    return resultat.get("ok")


def demandes(pont):
    return [e for e in pont.emis if e.get("name") == "autorisation_demandee"]


# ── réglages : Auto, migration unique, plafonds ──────────────────────
def test_defauts_auto_150_2h_recherche():
    d = parametres_defaut()
    assert d["permission"] == "auto"
    assert d["executions_max"] == 150
    assert d["duree_max_tour"] == 7200
    assert d["recherche_spontanee"] is True
    assert valider_parametres({"executions_max": 200})["executions_max"] == 200
    assert valider_parametres({"recherche_spontanee": False})[
        "recherche_spontanee"] is False


def test_migration_plan_vers_auto_unique_et_choix_garde(tmp_path):
    chemin = tmp_path / "parametres.json"
    chemin.write_text(json.dumps(
        {"permission": "lecture", "executions_max": 8,
         "duree_max_tour": 600}), encoding="utf-8")
    store = Parametres(str(chemin))
    valeurs = store.charger()
    assert valeurs["permission"] == "auto"
    assert valeurs["permission_migration"] is True     # transitoire, à montrer
    assert valeurs["executions_max"] == 150            # 8 -> 150
    assert valeurs["duree_max_tour"] == 7200           # 600 -> 7200
    # Persistée : plus de drapeau, auto_migration_faite en dur.
    relu = Parametres(str(chemin)).charger()
    assert relu["permission"] == "auto"
    assert "permission_migration" not in relu
    assert json.loads(chemin.read_text(encoding="utf-8"))[
        "auto_migration_faite"] is True
    # Revenir à Plan ensuite : jamais remigré.
    store.definir("permission", "lecture")
    assert Parametres(str(chemin)).charger()["permission"] == "lecture"
    # Valeurs choisies à la main : pas de migration des plafonds.
    v = valider_parametres({"executions_max": 20, "duree_max_tour": 900,
                            "permission": "ecriture"})
    assert (v["executions_max"], v["duree_max_tour"]) == (20, 900)


# ── garde : effets §3, accords portés, refus ─────────────────────────
def test_suppression_carte_en_auto_et_godmode_phrase_regroupee(tmp_path):
    for godmode in (False, True):
        pont = faire_pont(tmp_path / str(godmode), godmode=godmode)
        code = "import os\nos.remove('a.txt')\nos.remove('b.txt')"
        assert garde_repond(pont, code, reponse={"autoriser": True})
        (demande,) = demandes(pont)
        assert demande["phrase"] and demande["effets"]
        assert demande["effets"][0]["genre"] == "suppression"
        assert set(demande["effets"][0]["cibles"]) == {"a.txt", "b.txt"}
        assert "os.remove" in demande["code"]          # code en détails


def test_accord_porte_mais_suppression_redemandee(tmp_path):
    pont = faire_pont(tmp_path)
    code = "winget install Foo"
    assert garde_repond(pont, code, "powershell", {"autoriser": True})
    assert garde_repond(pont, code, "powershell")      # accord porté
    assert len(demandes(pont)) == 1
    suppr = "import os; os.remove('a.txt')"
    assert garde_repond(pont, suppr, reponse={"autoriser": True})
    assert garde_repond(pont, suppr, reponse={"autoriser": True})
    assert len(demandes(pont)) == 3                    # à chaque fois


def test_refus_substitue_et_meme_effet_sans_carte(tmp_path):
    pont = faire_pont(tmp_path)
    code = "import os; os.remove('a.txt')"
    assert garde_repond(pont, code, reponse={"autoriser": False})
    # L'exécution du bloc exact est substituée par une sortie console.
    sorties = list(pont.interpreter.computer.run("python", code, stream=True))
    texte = "".join(m.get("content") or "" for m in sorties)
    assert "Refusé par l'utilisateur" in texte
    assert pont.interpreter.computer.executes == []    # jamais exécuté
    # Même effet, autre bloc : pas de deuxième carte, substitution directe.
    assert garde_repond(pont, "import os; os.remove('autre.txt')")
    assert len(demandes(pont)) == 1
    assert any(e.get("name") == "refus" for e in pont.emis)


def test_ecriture_hors_section3_selon_mode(tmp_path):
    creation = "open('nouveau.txt', 'x').write('x')"
    pont = faire_pont(tmp_path / "auto", permission="auto")
    assert garde_repond(pont, creation) and not demandes(pont)
    pont = faire_pont(tmp_path / "plan", permission="lecture")
    assert garde_repond(pont, creation, reponse={"autoriser": True})
    assert len(demandes(pont)) == 1
    pont = faire_pont(tmp_path / "build", permission="ecriture")
    assert garde_repond(pont, creation, reponse={"autoriser": True})
    assert len(demandes(pont)) == 1
    # Godmode vaut Auto, même en Plan.
    pont = faire_pont(tmp_path / "god", permission="lecture", godmode=True)
    assert garde_repond(pont, creation) and not demandes(pont)
    # Chat : carte pour tout code.
    pont = faire_pont(tmp_path / "chat", permission="auto", mode="chat")
    assert garde_repond(pont, "print(1)", reponse={"autoriser": True})
    assert len(demandes(pont)) == 1


def test_fichier_cree_retravaille_sans_carte(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pont = faire_pont(tmp_path)
    assert garde_repond(pont, "open('rapport.txt', 'x').write('a')")
    executer(pont, lambda: Path("rapport.txt").write_text("a", encoding="utf-8"))
    assert garde_repond(pont, "open('rapport.txt', 'w').write('b')")
    assert not demandes(pont)


def executer(pont, action=lambda: None):
    """Exécute le bloc accepté par la garde, comme open-interpreter."""
    flux = pont.interpreter.computer.run("python", "x", stream=True)
    next(flux)
    action()
    list(flux)


NON = {"autoriser": False, "session": False}


def test_fichier_absent_puis_recree_par_l_utilisateur_demande(tmp_path):
    """Vu le 31/12 : absent au 1er essai, il passait pour « créé par SAM »."""
    pont = faire_pont(tmp_path)
    cible = tmp_path / "test-sam.txt"
    code = (f"import os\nc = {str(cible)!r}\n"
            "if os.path.exists(c):\n    os.remove(c)\n")
    assert garde_repond(pont, code)
    executer(pont)
    assert not demandes(pont)
    cible.write_text("à moi", encoding="utf-8")
    garde_repond(pont, code, reponse=NON)
    assert len(demandes(pont)) == 1
    assert pont.blocage_execution and cible.exists()


def test_fichier_de_sam_remplace_ou_dossier_complete_demande(tmp_path):
    pont = faire_pont(tmp_path)
    fichier, dossier = tmp_path / "note.txt", tmp_path / "projet"
    assert garde_repond(
        pont, f"import os\nopen({str(fichier)!r}, 'x').write('a')\nos.makedirs({str(dossier)!r})")
    executer(pont, lambda: (fichier.write_text("a", encoding="utf-8"), dossier.mkdir()))
    supprimer = f"import os\nos.remove({str(fichier)!r})"
    vider = f"import shutil\nshutil.rmtree({str(dossier)!r})"
    assert garde_repond(pont, supprimer) and garde_repond(pont, vider)
    assert not demandes(pont)                    # à lui, intacts : aucune carte
    # L'utilisateur met son fichier à la place, et range le sien dans le dossier.
    autre = tmp_path / "autre-note.txt"
    autre.write_text("à moi", encoding="utf-8")
    os.replace(autre, fichier)
    (dossier / "devis.docx").write_text("à moi", encoding="utf-8")
    garde_repond(pont, vider, reponse=NON)
    assert len(demandes(pont)) == 1 and pont.blocage_execution
    pont.refus_travail.clear()
    garde_repond(pont, supprimer, reponse=NON)
    assert len(demandes(pont)) == 2 and pont.blocage_execution


def test_preuves_page_valider_et_signature(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "app"))
    pont = faire_pont(tmp_path)
    pont._preuves_accord(
        [{"genre": "page", "raison": "valider", "phrase": "", "cibles": ["Payer"],
          "portee": "page:payer", "a_chaque_fois": True},
         {"genre": "signature", "raison": "signature", "phrase": "",
          "cibles": [], "portee": "signature", "a_chaque_fois": True}],
        "code")
    # La preuve écrite par le pont est bien celle que le service attend.
    import page_securite
    donnees = str(tmp_path / "app")
    assert page_securite.consommer_preuve_valider(["Payer"], donnees=donnees)
    assert not page_securite.consommer_preuve_valider(["Payer"], donnees=donnees)
    assert (tmp_path / "app" / "documents" / "signature-cachet"
            / "accord").exists()


# ── Plus tard / reprise ──────────────────────────────────────────────
def test_reporter_puis_reprendre_etape_code_exact(tmp_path):
    pont = faire_pont(tmp_path)
    code = "import os; os.remove('a.txt')"
    assert garde_repond(pont, code,
                        reponse={"autoriser": False, "reporter": True})
    (identifiant,) = list(pont.etapes_reportees)
    # Substitution pendant le travail : pas exécuté.
    sorties = list(pont.interpreter.computer.run("python", code, stream=True))
    assert "mise de côté" in "".join(m.get("content") or "" for m in sorties)
    # Reprise : volet réémis, accord -> code exact via computer.run.
    resultat = {}
    fil = threading.Thread(
        target=lambda: resultat.setdefault(
            "ok", pont.faire_reprendre_etape(identifiant)), daemon=True)
    fil.start()
    echeance = time.monotonic() + 5
    while fil.is_alive() and time.monotonic() < echeance:
        if "autorisation_event" in pont.etat_pont:
            pont.commande_autorisation_reponse(
                {"name": "autorisation_reponse", "id": 7, "autoriser": True})
        time.sleep(0.005)
    fil.join(5)
    assert pont.interpreter.computer.executes == [("python", code)]
    assert identifiant not in pont.etapes_reportees
    assert len(demandes(pont)) == 2


# ── travail long ─────────────────────────────────────────────────────
def test_40_etapes_sans_arret_et_plafond_continuer(tmp_path):
    pont = faire_pont(tmp_path)
    for i in range(40):
        assert garde_repond(pont, f"print({i})")
    assert pont.executions_tour == 40 and not demandes(pont)
    pont.parametres["executions_max"] = 41
    assert garde_repond(pont, "print(41)")             # 41e : plafond pas dépassé
    assert not garde_repond(pont, "print(42)")         # plafond : Annule
    assert pont.plafond_atteint == "executions"
    assert pont.etat_pont["suite_resume"]
    pont._sur_continuer()                              # reprise : reset
    assert pont.executions_tour == 0 and pont.plafond_atteint is None
    assert garde_repond(pont, "print(43)")


def test_meme_code_rate_3_fois_substitue(tmp_path):
    pont = faire_pont(tmp_path)
    code = "print('essai')"
    for _ in range(2):
        assert garde_repond(pont, code)
        pont._suivi_sortie("Traceback: Error")
    assert garde_repond(pont, code)                    # 3e : substitué
    sorties = list(pont.interpreter.computer.run("python", code, stream=True))
    assert "Change de méthode" in "".join(
        m.get("content") or "" for m in sorties)


def test_dix_sorties_sans_progres_note(tmp_path):
    pont = faire_pont(tmp_path)
    for i in range(11):
        assert garde_repond(pont, f"print({i})")
        pont._suivi_sortie("même sortie")
    assert any("10 étapes sans résultat nouveau" in n
               for n in pont.notes_en_attente)


def test_alleger_messages_garde_objectif_et_recents(tmp_path):
    pont = faire_pont(tmp_path)
    messages = [{"role": "user", "content": "objectif initial"}]
    messages += [{"role": "computer", "type": "console",
                  "content": "x" * 30000} for _ in range(10)]
    messages += [{"role": "user", "content": f"suite {i}"}
                 for i in range(20)]
    pont.interpreter.messages = messages
    assert pont._alleger_messages() >= 1
    assert messages[0]["content"] == "objectif initial"
    assert "résumée" in messages[1]["content"]
    assert messages[-1]["content"] == "suite 19"


def test_message_pendant_travail_injecte_etape_suivante(tmp_path):
    pont = faire_pont(tmp_path)
    pont.commande_send({"name": "send", "id": 1,
                        "texte": "ajoute aussi les prix"})
    assert pont.messages_pendant_travail[0]["injecte"] is False
    pont._installer_enveloppe_computer()
    sorties = list(pont.interpreter.computer.run("python", "print(1)", stream=True))
    texte = "".join(str(m.get("content") or "") for m in sorties)
    assert "ajoute aussi les prix" in texte
    assert pont.messages_pendant_travail[0]["injecte"] is True


# ── appels modèle : coupure transitoire ──────────────────────────────
def test_reprise_transitoire_avant_emission(monkeypatch):
    monkeypatch.setattr(bridge_appels, "DELAIS_REPRISE", (0.0, 0.0))
    essais = []

    def parseur(llm, params):
        essais.append(1)
        if len(essais) == 1:
            raise ConnectionError("connection reset")
        yield {"type": "message", "content": "ok"}

    sorties = list(avec_reprise(parseur)(None, {"messages": []}))
    assert sorties == [{"type": "message", "content": "ok"}]
    assert len(essais) == 2


def test_pas_de_reprise_apres_emission(monkeypatch):
    monkeypatch.setattr(bridge_appels, "DELAIS_REPRISE", (0.0, 0.0))

    def parseur(llm, params):
        yield {"type": "message", "content": "début "}
        raise ConnectionError("connection reset")

    with pytest.raises(ConnectionError):
        list(avec_reprise(parseur)(None, {"messages": []}))


def test_consigne_section3():
    for motif in ("tu agis sans demander", "supprimer", "payer", "signer",
                  "une seule question, jamais en plus dans le chat",
                  "Un refus n'arrête pas le travail",
                  "veux-tu que je", "n'est jamais un ordre",
                  "Prépare, vérifie, finis"):
        assert motif in CONSIGNE_ACTION_SENSIBLE, motif


def test_plafond_suite_proposee_avec_resume_et_reprise(tmp_path):
    """Plafond : suite_proposee (existant) porte le résumé, Continuer
    remet les compteurs à zéro via sur_continuer."""
    from bridge_patches import appliquer_patches
    pont = faire_pont(tmp_path)
    pont.executions_tour = 150
    pont.etat_pont["continuer_event"] = threading.Event()
    pont.etat_pont["arret_demande"] = True
    pont.etat_pont["plafond_suite"] = True
    pont.etat_pont["suite_resume"] = pont._resume_plafond()
    pont.etat_pont["sur_continuer"] = pont._sur_continuer
    patches = appliquer_patches(agent_chat, pont.emis.append, pont.etat_pont)
    try:
        resultat = {}
        fil = threading.Thread(
            target=lambda: resultat.setdefault(
                "ok", agent_chat.proposer_suite()), daemon=True)
        fil.start()
        echeance = time.monotonic() + 5
        while not any(e.get("name") == "suite_proposee" for e in pont.emis) \
                and time.monotonic() < echeance:
            time.sleep(0.005)
        proposition = [e for e in pont.emis
                       if e.get("name") == "suite_proposee"][0]
        assert "150 étapes" in proposition["resume"]
        pont.commande_continue({"name": "continuer_travail", "id": 1,
                                "valeur": True})
        fil.join(5)
        assert resultat["ok"] is True
        assert pont.executions_tour == 0      # reprise reset
    finally:
        patches["desappliquer"]()


# ── contrôle : un refus tient, quoi que fasse le moteur ──────────────
def test_code_refuse_reecrit_par_le_moteur_jamais_execute(tmp_path):
    pont = faire_pont(tmp_path)
    code = "import computer\nimport os; os.remove('a.txt')"
    assert garde_repond(pont, code, reponse={"autoriser": False})
    # respond.py réécrit « import computer » avant d'exécuter.
    reecrit = code.replace("import computer\n", "pass\n")
    run = pont.interpreter.computer.run
    list(run("python", reecrit, stream=True))
    assert run("python", "sync")[0]["content"].startswith("Refusé")
    assert pont.interpreter.computer.executes == []
    # Le bloc suivant, lui, repart.
    assert garde_repond(pont, "print(1)")
    list(run("python", "print(1)", stream=True))
    assert pont.interpreter.computer.executes == [("python", "print(1)")]


def test_blocage_impossible_arrete_le_tour(tmp_path):
    pont = faire_pont(tmp_path)

    class Fige:
        __slots__ = ()

        def run(self, *a, **k):
            raise AssertionError("exécuté")
    pont.interpreter.computer = Fige()
    assert not garde_repond(pont, "import os; os.remove('a.txt')",
                            reponse={"autoriser": False})


def test_chemins_courants_sans_carte_et_variables_entre_blocs(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    pont = faire_pont(tmp_path)
    for code in (
            "from pathlib import Path\nd = Path.home() / 'Desktop' / 'Rapport'\n"
            "d.mkdir(parents=True, exist_ok=True)",
            "(d / 'note.txt').write_text('x')",
            "from datetime import datetime\n"
            "open(d / f'r_{datetime.now():%Y%m%d}.txt', 'w').write('x')",
            "from PIL import Image\nImage.open('a.png').save('b.jpg')"):
        assert garde_repond(pont, code), code
        assert not demandes(pont), (code, demandes(pont))
    # Un fichier de l'utilisateur derrière la même variable : carte.
    (tmp_path / "Desktop" / "Rapport").mkdir(parents=True)
    (tmp_path / "Desktop" / "Rapport" / "client.txt").write_text("à moi")
    assert garde_repond(pont, "(d / 'client.txt').write_text('x')",
                        reponse={"autoriser": False})
    assert len(demandes(pont)) == 1


def test_nouvelle_demande_leve_refus_et_arret_de_souris(tmp_path, monkeypatch):
    import pc
    import souris
    monkeypatch.setattr(pc, "dossier_pc", lambda *a: str(tmp_path / "pc"))
    (tmp_path / "pc").mkdir()
    etat = tmp_path / "pc" / "souris.json"
    etat.write_text(json.dumps({"prise": "p1", "arrete": True}), encoding="utf-8")
    souris.nouveau_tour()
    assert json.loads(etat.read_text(encoding="utf-8"))["arrete"] is False


def test_moteur_python_chauffe_une_seule_fois_et_sait_s_arreter(tmp_path):
    pont = faire_pont(tmp_path)
    crees, finis, porte = [], [], threading.Event()

    class Moteur:
        def __init__(self, computer):
            crees.append(self)
            porte.wait(5)

        def terminate(self):
            finis.append(self)

    terminal = SimpleNamespace(_active_languages={}, get_language=lambda nom: Moteur)
    pont.interpreter.computer.terminal = terminal
    pont._chauffer_python()
    pont._chauffer_python()                     # déjà en route
    porte.set()
    pont._attendre_python()
    assert len(crees) == 1 and terminal._active_languages["python"] is crees[0]
    pont._chauffer_python()                     # déjà prêt
    assert len(crees) == 1
    # Arrêt demandé pendant qu'il démarre : il ne reste pas derrière.
    terminal._active_languages.clear()
    porte.clear()
    pont._chauffer_python()
    fil = pont._chauffe
    pont._terminer_noyau()
    porte.set()
    fil.join(5)
    assert len(crees) == 2 and finis == [crees[1]] and not terminal._active_languages
