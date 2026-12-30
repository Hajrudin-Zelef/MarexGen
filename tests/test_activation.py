"""Tests lot 19-1 : fichier d'activation et premier lancement (Python).

Aucun réseau, aucune vraie clé : clés factices uniques par test (le
masquage des secrets connus est global au processus).
"""

import base64
import json
import logging
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import activation
import agent_chat
from bridge import Pont as PontReel
from bridge_autorisations import semble_ecriture
from bridge_coffre import dechiffrer_coffre
from bridge_patches import load_coffre_pont
from bridge_securite import code_touche_fichier_protege, masquer

CLE = "cle-factice-activation-9f8e7d6c"
CLE_RECHERCHE = "cle-recherche-factice-1a2b3c4d"
MOT_DE_PASSE = "mot-de-passe-factice"


# ── module activation : aller-retour et refus ───────────────────────────────
def test_aller_retour():
    code, contenu = activation.creer_activation(
        "Exemple", "deepseek", CLE, "tavily", CLE_RECHERCHE)
    assert re.fullmatch(r"[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}", code)
    assert not set(code) & set("01ILO")
    donnees = activation.lire_activation(contenu, code)
    assert donnees["nom"] == "Exemple"
    assert donnees["fournisseur"] == "deepseek"
    assert donnees["cle"] == CLE
    assert donnees["moteur_recherche"] == "tavily"
    assert donnees["cle_recherche"] == CLE_RECHERCHE
    # Code saisi en minuscules, sans tirets, avec espaces : même lecture.
    saisi = " " + code.replace("-", "").lower() + " "
    assert activation.lire_activation(contenu, saisi)["cle"] == CLE


def test_code_faux_et_fichier_modifie():
    code, contenu = activation.creer_activation("Exemple", "freeai", CLE)
    faux = "AAAA-AAAA-AAAA" if code != "AAAA-AAAA-AAAA" else "BBBB-BBBB-BBBB"
    with pytest.raises(activation.ErreurActivation) as e:
        activation.lire_activation(contenu, faux)
    assert CLE not in str(e.value) and code not in str(e.value)
    # Un octet du jeton chiffré modifié : refus, même phrase claire.
    enveloppe = json.loads(contenu.decode("utf-8"))
    jeton = enveloppe["token"]
    enveloppe["token"] = ("A" if jeton[0] != "A" else "B") + jeton[1:]
    modifie = json.dumps(enveloppe).encode("utf-8")
    with pytest.raises(activation.ErreurActivation):
        activation.lire_activation(modifie, code)
    with pytest.raises(activation.ErreurActivation):
        activation.lire_activation(b"pas un fichier", code)
    with pytest.raises(activation.ErreurActivation):
        activation.lire_activation(contenu, "trop-court")


def test_date_passee():
    il_y_a_8_jours = datetime.now(timezone.utc) - timedelta(days=8)
    code, contenu = activation.creer_activation(
        "Exemple", "opencode", CLE, maintenant=il_y_a_8_jours)
    with pytest.raises(activation.ErreurActivation) as e:
        activation.lire_activation(contenu, code)
    assert "7 jours" in str(e.value)
    # À 7 jours pile, encore valable ; une seconde après, refusée.
    depart = datetime.now(timezone.utc) - timedelta(days=7)
    code, contenu = activation.creer_activation(
        "Exemple", "opencode", CLE, maintenant=depart)
    limite = depart + timedelta(days=7)
    assert activation.lire_activation(
        contenu, code, maintenant=limite)["cle"] == CLE
    with pytest.raises(activation.ErreurActivation):
        activation.lire_activation(
            contenu, code, maintenant=limite + timedelta(seconds=1))


def test_aucune_cle_en_clair_fichier_ni_journaux(caplog, capsys):
    with caplog.at_level(logging.DEBUG):
        code, contenu = activation.creer_activation(
            "Exemple", "openrouter", CLE, "exa", CLE_RECHERCHE)
        activation.lire_activation(contenu, code)
        with pytest.raises(activation.ErreurActivation):
            activation.lire_activation(contenu, "AAAA-AAAA-AAAA")
    assert CLE.encode() not in contenu
    assert CLE_RECHERCHE.encode() not in contenu
    assert code.encode() not in contenu
    assert code.replace("-", "").encode() not in contenu
    sortie = capsys.readouterr()
    for texte in (sortie.out, sortie.err, caplog.text):
        assert CLE not in texte and CLE_RECHERCHE not in texte
        assert code not in texte
    # Enregistrés comme secrets connus : masqués dans la conversation.
    assert CLE not in masquer(f"la clé est {CLE} voilà")
    assert code not in masquer(f"le code est {code} voilà")


def test_choix_refuses():
    for args in (("", "deepseek", CLE), ("Exemple", "ollama", CLE),
                 ("Exemple", "deepseek", ""), ("Exemple", "deepseek", CLE, "inconnu", "x"),
                 ("Exemple", "deepseek", CLE, "", CLE_RECHERCHE)):
        with pytest.raises(activation.ErreurActivation) as e:
            activation.creer_activation(*args)
        assert CLE not in str(e.value)


def test_sam_ne_peut_ni_creer_ni_lire():
    for code in (
            "open('Activation-Exemple.marexgen', 'rb').read()",
            "import subprocess; subprocess.run(['python', 'src/activation.py'])",
            "import activation; activation.creer_activation('x', 'deepseek', 'y')",
            "from activation import lire_activation",
            "envoyer({'name': 'activation_creer'})",
            "envoyer({'name': 'premier_lancement'})",
    ):
        assert code_touche_fichier_protege(code), code
        assert semble_ecriture(code, "python"), code
    assert not code_touche_fichier_protege("print('bonjour')")


def test_cli_refuse_toujours_sans_recopier_argv():
    resultat = subprocess.run(
        [sys.executable, str(RACINE / "src" / "activation.py"),
         "creer", CLE],
        capture_output=True, text=True, timeout=30)
    assert resultat.returncode != 0
    assert CLE not in resultat.stdout and CLE not in resultat.stderr


# ── pont : premier lancement, authentification, lancement suivant ────────────
class PontDirect:
    """Pont réel sans boucle : commandes traitées en direct, événements
    collectés. Données dans un dossier jetable (MAREXGEN_DATA)."""

    def __init__(self, base, monkeypatch):
        monkeypatch.setenv("MAREXGEN_DATA", str(base))
        monkeypatch.delenv("MAREXGEN_COFFRE", raising=False)
        monkeypatch.delenv("MAREXGEN_APP", raising=False)
        self.base = Path(base)
        self.emis = []
        self.pont = PontReel(lambda: None, self.emis.append, {
            "interpreter": SimpleNamespace(messages=[]),
            "load_coffre": load_coffre_pont,
            "configurer": False,
            "planificateur": False,
            "catalogue_openrouter": {},
        })
        self._id = 0

    def commande(self, commande_nom, **champs):
        self._id += 1
        self.pont.traiter_commande(
            {"name": commande_nom, "id": self._id, **champs})
        reponses = [e for e in self.emis if e.get("id") == self._id]
        assert reponses, commande_nom
        return reponses[-1]


@pytest.fixture
def coffre_restaure():
    avant = (agent_chat.COFFRE, agent_chat.FICHIER_MEMOIRE)
    yield
    agent_chat.COFFRE, agent_chat.FICHIER_MEMOIRE = avant


def _preparer(pont, fournisseur, cle):
    rep = pont.commande(
        "activation_creer", nom="Exemple", fournisseur=fournisseur, cle=cle,
        moteur_recherche="tavily", cle_recherche=CLE_RECHERCHE)
    assert rep["name"] == "ok", rep
    assert cle not in json.dumps(rep)          # la clé ne repart pas
    assert CLE_RECHERCHE not in json.dumps(rep)
    return rep["code"], rep["contenu"]


@pytest.mark.parametrize("fournisseur,hote,cle_coffre", [
    ("deepseek", "api.deepseek.com", True),
    ("openrouter", "openrouter.ai", True),
    ("opencode", "opencode.ai", True),
    ("freeai", "www.freeai.com", False),
    ("freellmapi", "nevallm.neva-ci.pro", False),
])
def test_chaque_fournisseur_premier_et_suivant(
        fournisseur, hote, cle_coffre, tmp_path, monkeypatch, coffre_restaure):
    cle = f"cle-factice-{fournisseur}-5e6f7a8b"
    preparateur = PontDirect(tmp_path / "preparateur", monkeypatch)
    code, contenu = _preparer(preparateur, fournisseur, cle)

    # Premier lancement sur le nouveau PC.
    nouveau = PontDirect(tmp_path / "nouveau", monkeypatch)
    rep = nouveau.commande(
        "premier_lancement", password=MOT_DE_PASSE, mode="activation",
        contenu=contenu, code=code)
    assert rep["name"] == "ok", rep
    assert rep["fournisseur"] == fournisseur
    assert rep["hote"] == hote
    assert rep["cle_appli"] == ("" if cle_coffre else cle)
    assert rep["moteur_recherche"] == "tavily"
    assert rep["cle_recherche"] == CLE_RECHERCHE
    if cle_coffre:
        assert cle not in json.dumps(rep)
    # Coffre créé : app_password = mot de passe choisi, clé dedans ou non.
    brut = (tmp_path / "nouveau" / "coffre.enc").read_bytes()
    assert cle.encode() not in brut
    secrets = dechiffrer_coffre(brut, MOT_DE_PASSE)
    assert secrets["app_password"] == MOT_DE_PASSE
    assert (cle in secrets.values()) is cle_coffre
    # Paramètres : choisi seul actif + prioritaire, moteur seul actif.
    parametres = json.loads(
        (tmp_path / "nouveau" / "parametres.json").read_text("utf-8"))
    assert parametres["permission"] == "auto"      # lot 19-5 : Auto au départ
    actifs = [f for f, e in parametres["fournisseurs"].items() if e["actif"]]
    assert actifs == [fournisseur]
    assert parametres["modele_prioritaire"] == \
        parametres["fournisseurs"][fournisseur]["modeles"][0]
    assert [m["nom"] for m in parametres["moteurs"] if m["actif"]] == ["tavily"]
    # Authentification dans la foulée (même processus).
    rep = nouveau.commande("authenticate", password=MOT_DE_PASSE)
    assert rep["name"] == "auth_ok", rep
    assert nouveau.pont.etat.slots[0].fournisseur_id == fournisseur
    assert nouveau.pont.etat.slots[0].api_key == cle

    # Lancement suivant : nouveau pont, mêmes données. Clé appli
    # transmise avant l'auth pour freeai/freellmapi (DPAPI côté Go).
    suivant = PontDirect(tmp_path / "nouveau", monkeypatch)
    if not cle_coffre:
        rep = suivant.commande(
            "fournisseurs_cles",
            cles={fournisseur: {"cle": cle, "hote": hote}})
        assert rep["name"] == "ok", rep
    rep = suivant.commande("authenticate", password=MOT_DE_PASSE)
    assert rep["name"] == "auth_ok", rep
    assert suivant.pont.etat.slots[0].fournisseur_id == fournisseur
    assert suivant.pont.etat.slots[0].api_key == cle


def test_cle_appli_arrivee_apres_auth(tmp_path, monkeypatch, coffre_restaure):
    """Ordre actuel corrigé : coffre neuf freeai, clé DPAPI transmise
    après authenticate — l'auth passe (mot de passe vérifié), les slots
    se posent à l'arrivée de la clé. Mauvais mot de passe : refusé."""
    cle = "cle-factice-freeai-apres-9a8b7c6d"
    preparateur = PontDirect(tmp_path / "preparateur", monkeypatch)
    code, contenu = _preparer(preparateur, "freeai", cle)
    nouveau = PontDirect(tmp_path / "nouveau", monkeypatch)
    rep = nouveau.commande(
        "premier_lancement", password=MOT_DE_PASSE, mode="activation",
        contenu=contenu, code=code)
    assert rep["name"] == "ok", rep

    suivant = PontDirect(tmp_path / "nouveau", monkeypatch)
    rep = suivant.commande("authenticate", password="mauvais-mot-de-passe")
    assert rep["name"] == "auth_erreur", rep
    rep = suivant.commande("authenticate", password=MOT_DE_PASSE)
    assert rep["name"] == "auth_ok", rep
    assert suivant.pont.etat.slots == []
    rep = suivant.commande(
        "fournisseurs_cles",
        cles={"freeai": {"cle": cle, "hote": "www.freeai.com"}})
    assert rep["name"] == "ok", rep
    assert suivant.pont.etat.slots[0].fournisseur_id == "freeai"
    assert suivant.pont.etat.slots[0].api_key == cle


@pytest.mark.parametrize("fournisseur,cle_coffre", [
    ("deepseek", True), ("freeai", False)])
def test_mode_propre_cle(fournisseur, cle_coffre, tmp_path, monkeypatch,
                         coffre_restaure):
    cle = f"cle-factice-propre-{fournisseur}-3c4d5e6f"
    nouveau = PontDirect(tmp_path / "nouveau", monkeypatch)
    rep = nouveau.commande(
        "premier_lancement", password=MOT_DE_PASSE, mode="cle",
        fournisseur=fournisseur, cle=cle)
    assert rep["name"] == "ok", rep
    assert rep["cle_appli"] == ("" if cle_coffre else cle)
    assert rep["moteur_recherche"] == "" and rep["cle_recherche"] == ""
    rep = nouveau.commande("authenticate", password=MOT_DE_PASSE)
    assert rep["name"] == "auth_ok", rep
    assert nouveau.pont.etat.slots[0].fournisseur_id == fournisseur


def test_demande_renvoyee_rend_la_meme_reponse(tmp_path, monkeypatch, coffre_restaure):
    """PC lent : l'appli renvoie la demande ; la clé d'appli revient encore."""
    nouveau = PontDirect(tmp_path / "nouveau", monkeypatch)
    demande = dict(password=MOT_DE_PASSE, mode="cle", fournisseur="freeai", cle=CLE)
    premiere = nouveau.commande("premier_lancement", **demande)
    avant = (tmp_path / "nouveau" / "coffre.enc").read_bytes()
    seconde = nouveau.commande("premier_lancement", **demande)
    assert premiere["name"] == seconde["name"] == "ok"
    assert seconde["cle_appli"] == CLE
    assert (tmp_path / "nouveau" / "coffre.enc").read_bytes() == avant
    assert nouveau.commande("authenticate", password=MOT_DE_PASSE)["name"] == "auth_ok"
    assert nouveau.commande("premier_lancement", **demande)["name"] == "erreur"


def test_coffre_existant_jamais_ecrase(tmp_path, monkeypatch, coffre_restaure):
    nouveau = PontDirect(tmp_path / "nouveau", monkeypatch)
    rep = nouveau.commande(
        "premier_lancement", password=MOT_DE_PASSE, mode="cle",
        fournisseur="deepseek", cle=CLE)
    assert rep["name"] == "ok", rep
    avant = (tmp_path / "nouveau" / "coffre.enc").read_bytes()
    rep = nouveau.commande(
        "premier_lancement", password="autre-mot-de-passe", mode="cle",
        fournisseur="openrouter", cle="cle-factice-autre-7d8e9f0a")
    assert rep["name"] == "erreur", rep
    assert (tmp_path / "nouveau" / "coffre.enc").read_bytes() == avant
    # coffre_creer existant : même refus, inchangé.
    rep = nouveau.commande(
        "coffre_creer", password="x", app_password="y",
        cles={"deepseek_api_key": CLE})
    assert rep["name"] == "erreur", rep
    assert (tmp_path / "nouveau" / "coffre.enc").read_bytes() == avant


def test_activation_abimee_rien_enregistre(tmp_path, monkeypatch,
                                           coffre_restaure):
    preparateur = PontDirect(tmp_path / "preparateur", monkeypatch)
    code, contenu = _preparer(preparateur, "deepseek", CLE)
    nouveau = PontDirect(tmp_path / "nouveau", monkeypatch)
    for mauvais_code, mauvais_contenu in (
            ("AAAA-AAAA-AAAA", contenu),
            (code, base64.b64encode(b"abime").decode("ascii")),
            (code, "pas-du-base64!!")):
        rep = nouveau.commande(
            "premier_lancement", password=MOT_DE_PASSE, mode="activation",
            contenu=mauvais_contenu, code=mauvais_code)
        assert rep["name"] == "erreur", rep
        assert CLE not in rep["message"] and code not in rep["message"]
        assert not (tmp_path / "nouveau" / "coffre.enc").exists()
        assert not (tmp_path / "nouveau" / "parametres.json").exists()
    # Date passée : même refus, rien d'enregistré.
    vieux_code, vieux = activation.creer_activation(
        "Exemple", "deepseek", CLE,
        maintenant=datetime.now(timezone.utc) - timedelta(days=8))
    rep = nouveau.commande(
        "premier_lancement", password=MOT_DE_PASSE, mode="activation",
        contenu=base64.b64encode(vieux).decode("ascii"), code=vieux_code)
    assert rep["name"] == "erreur" and "7 jours" in rep["message"]
    assert not (tmp_path / "nouveau" / "coffre.enc").exists()
    assert not (tmp_path / "nouveau" / "parametres.json").exists()
    # Et le bon fichier passe toujours après ces refus.
    rep = nouveau.commande(
        "premier_lancement", password=MOT_DE_PASSE, mode="activation",
        contenu=contenu, code=code)
    assert rep["name"] == "ok", rep


def test_activation_creer_erreur_sans_secret(tmp_path, monkeypatch,
                                             coffre_restaure, caplog, capsys):
    pont = PontDirect(tmp_path / "preparateur", monkeypatch)
    with caplog.at_level(logging.DEBUG):
        rep = pont.commande(
            "activation_creer", nom="Exemple", fournisseur="ollama", cle=CLE)
    assert rep["name"] == "erreur"
    assert CLE not in json.dumps(rep)
    sortie = capsys.readouterr()
    assert CLE not in sortie.out + sortie.err + caplog.text
    assert os.path.exists(tmp_path / "preparateur")  # dossier de données seul
