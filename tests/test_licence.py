"""Tests lot 19-3 : licence obligatoire (Python).

Clés créées à la volée dans chaque test, aucun réseau, aucune vraie
clé. Les valeurs de numéro PC sont les mêmes que dans les tests Go
win/ et tools/ (même calcul, trois langages).
"""

import base64
import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey)

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import activation
import licence
from bridge import Pont
from bridge_autorisations import semble_ecriture
from bridge_coffre import chiffrer_coffre
from bridge_securite import code_touche_fichier_protege
from bridge_sessions import Sessions
from bridge_settings import Parametres

NUMERO = "GD6K-H9MC-TM5B-D5ZA"
AUTRE_NUMERO = "2R7U-DGDQ-8KAN-CGCM"
AUJOURDHUI = date(2027, 1, 15)


def paire():
    privee = Ed25519PrivateKey.generate()
    graine = privee.private_bytes_raw()
    publique = privee.public_key().public_bytes_raw()
    return graine, publique


def licence_annuelle(graine, numero=NUMERO, debut=AUJOURDHUI,
                     creation=None):
    return licence.creer_licence(
        graine, numero, licence.TYPE_ANNUELLE, debut=debut,
        creation=creation or debut)


# ── numéro de ce PC : valeurs communes Go win/tools + Python ────────────────
@pytest.mark.parametrize("guid,attendu", [
    ("{12345678-1234-1234-1234-1234567890ab}", "GD6K-H9MC-TM5B-D5ZA"),
    ("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "2R7U-DGDQ-8KAN-CGCM"),
    ("00000000-0000-0000-0000-000000000001", "5M27-FDFC-Q3S3-35EH"),
])
def test_numero_pc_valeurs_communes(guid, attendu):
    assert licence.numero_pc_depuis_guid(guid) == attendu
    # Accolades et casse ne changent rien.
    assert licence.numero_pc_depuis_guid(
        guid.strip("{}").upper()) == attendu


def test_numero_pc_faute_de_frappe():
    assert licence.valider_numero_pc(NUMERO.lower().replace("-", " ")) == NUMERO
    faute = NUMERO[:-1] + ("A" if NUMERO[-1] != "A" else "B")
    with pytest.raises(licence.ErreurLicence):
        licence.valider_numero_pc(faute)
    with pytest.raises(licence.ErreurLicence):
        licence.numero_pc_depuis_guid("")


# ── verdicts ────────────────────────────────────────────────────────────────
def test_licence_valable_et_messagerie():
    graine, publique = paire()
    texte = licence_annuelle(graine)
    verdict = licence.analyser_licence(texte, publique, NUMERO, AUJOURDHUI)
    assert verdict["etat"] == "valable"
    assert verdict["type"] == "annuelle"
    assert verdict["fin"] == (AUJOURDHUI + timedelta(days=365)).isoformat()
    # Espaces, retours à la ligne et tirets perdus par la messagerie.
    abime = texte.replace("-", "\n").lower() + "  \n"
    assert licence.analyser_licence(
        abime, publique, NUMERO, AUJOURDHUI)["etat"] == "valable"
    sans_tirets = texte.replace("-", "")
    assert licence.analyser_licence(
        sans_tirets, publique, NUMERO, AUJOURDHUI)["etat"] == "valable"


def test_licence_vie_jamais_finie_ni_bloquee_par_la_date():
    graine, publique = paire()
    texte = licence.creer_licence(graine, NUMERO, licence.TYPE_VIE,
                                  creation=AUJOURDHUI)
    recente = datetime(2030, 1, 1, tzinfo=timezone.utc)
    verdict = licence.analyser_licence(
        texte, publique, NUMERO, date(2020, 1, 2),
        date_recente_vue=recente)
    assert verdict["etat"] == "valable" and verdict["fin"] == ""


def test_licence_caractere_change_autre_cle_autre_pc_incomplete():
    graine, publique = paire()
    texte = licence_annuelle(graine)
    corps = texte.replace("-", "")
    change = corps[:10] + ("A" if corps[10] != "A" else "B") + corps[11:]
    verdict = licence.analyser_licence(change, publique, NUMERO, AUJOURDHUI)
    assert verdict["etat"] == "invalide"
    assert verdict["message"] == licence.MESSAGE_INVALIDE
    _, autre_publique = paire()
    assert licence.analyser_licence(
        texte, autre_publique, NUMERO, AUJOURDHUI)["etat"] == "invalide"
    verdict = licence.analyser_licence(
        texte, publique, AUTRE_NUMERO, AUJOURDHUI)
    assert verdict["etat"] == "autre_pc"
    assert verdict["message"] == (
        "Cette licence est pour un autre PC. Vérifie le numéro.")
    verdict = licence.analyser_licence(
        texte[:40], publique, NUMERO, AUJOURDHUI)
    assert verdict["etat"] == "incomplete"
    assert verdict["message"] == (
        "Il manque un morceau. Copie toute la licence, puis réessaie.")


def test_licence_finie_message_exact():
    graine, publique = paire()
    debut = date(2025, 6, 1)
    texte = licence_annuelle(graine, debut=debut)
    fin = debut + timedelta(days=365)
    verdict = licence.analyser_licence(texte, publique, NUMERO, fin)
    assert verdict["etat"] == "finie"
    assert verdict["message"] == (
        f"Ta licence est finie depuis le {fin.strftime('%d/%m/%Y')}. "
        "Tes documents sont toujours là.")
    # La veille de la fin, encore valable.
    assert licence.analyser_licence(
        texte, publique, NUMERO, fin - timedelta(days=1))["etat"] == "valable"


def test_date_reculee_annuelle():
    graine, publique = paire()
    texte = licence_annuelle(graine)
    recente = datetime(2027, 6, 1, tzinfo=timezone.utc)
    verdict = licence.analyser_licence(
        texte, publique, NUMERO,
        datetime(2027, 1, 15, tzinfo=timezone.utc),
        date_recente_vue=recente)
    assert verdict["etat"] == "date_fausse"
    assert verdict["message"] == (
        "La date de ce PC n'est pas bonne. Corrige-la, puis réessaie.")
    # 48 h ou moins : pas de blocage.
    recente = datetime(2027, 1, 17, tzinfo=timezone.utc)
    assert licence.analyser_licence(
        texte, publique, NUMERO,
        datetime(2027, 1, 15, tzinfo=timezone.utc),
        date_recente_vue=recente)["etat"] == "valable"


def test_fichier_licence_modifie_refuse(tmp_path):
    graine, publique = paire()
    chemin = str(tmp_path / "licence.json")
    licence.ecrire_licence(licence_annuelle(graine), chemin)
    assert licence.verdict_fichier(
        publique, NUMERO, chemin, AUJOURDHUI)["etat"] == "valable"
    donnees = json.loads(Path(chemin).read_text(encoding="utf-8"))
    donnees["licence"] = donnees["licence"][:-4] + "AAAA"
    Path(chemin).write_text(json.dumps(donnees), encoding="utf-8")
    assert licence.verdict_fichier(
        publique, NUMERO, chemin, AUJOURDHUI)["etat"] == "invalide"
    Path(chemin).write_text("pas du json", encoding="utf-8")
    assert licence.verdict_fichier(
        publique, NUMERO, chemin, AUJOURDHUI)["etat"] == "invalide"
    assert licence.verdict_fichier(
        publique, NUMERO, str(tmp_path / "absent.json"),
        AUJOURDHUI)["etat"] == "absente"


def test_remplacement_plus_courte_refusee():
    graine, publique = paire()
    ancienne = licence.analyser_licence(
        licence_annuelle(graine, debut=date(2027, 6, 1)),
        publique, NUMERO, AUJOURDHUI)
    courte = licence.analyser_licence(
        licence_annuelle(graine, debut=AUJOURDHUI),
        publique, NUMERO, AUJOURDHUI)
    with pytest.raises(licence.ErreurLicence):
        licence.verifier_remplacement(ancienne, courte)
    longue = licence.analyser_licence(
        licence.creer_licence(graine, NUMERO, licence.TYPE_VIE,
                              creation=AUJOURDHUI),
        publique, NUMERO, AUJOURDHUI)
    licence.verifier_remplacement(ancienne, longue)  # à vie : plus tard
    licence.verifier_remplacement({"etat": "absente"}, courte)


def test_renouvellement_avant_et_apres_la_fin():
    entree = {"fin": "2027-06-01"}
    assert licence.debut_renouvellement(
        entree, date(2027, 1, 15)) == date(2027, 6, 1)
    assert licence.debut_renouvellement(
        entree, date(2027, 7, 1)) == date(2027, 7, 1)


def test_trois_cles_publiques_identiques():
    contenus = [(RACINE / d / "cle_publique.txt").read_text().strip()
                for d in ("win", "tools", "src")]
    assert contenus[0] == contenus[1] == contenus[2]
    # Emplacement vide reconnaissable livré, ou vraie clé base64 32 octets.
    if contenus[0] != licence.CLE_PUBLIQUE_A_REMPLACER:
        assert len(base64.b64decode(contenus[0], validate=True)) == 32


def test_construction_refusee_sans_cle_publique():
    for script in ("build-windows.ps1", "creer-installateur.ps1",
                   "creer-outils.ps1"):
        texte = (RACINE / "scripts" / script).read_text(encoding="utf-8")
        assert "VerifierClePubliqueLicence $Racine" in texte, script
        assert "A_REMPLACER_PAR_LA_CLE_PUBLIQUE" in texte, script
        assert "creer-cle-licence.py" in texte, script
        assert "Construction refusee" in texte, script
    assembleur = (RACINE / "scripts" / "assembler-portable.ps1").read_text(
        encoding="utf-8")
    assert "src\\cle_publique.txt" in assembleur
    assert "cle-licence.enc" in assembleur


# ── activation avec / sans licence ──────────────────────────────────────────
def test_activation_avec_et_sans_licence():
    graine, _ = paire()
    texte = licence_annuelle(graine)
    code, contenu = activation.creer_activation(
        "Exemple", "deepseek", "cle-factice-licence-1", licence_texte=texte)
    assert activation.lire_activation(contenu, code)["licence"] == texte
    code, contenu = activation.creer_activation(
        "Exemple", "deepseek", "cle-factice-licence-2")
    assert activation.lire_activation(contenu, code)["licence"] == ""


# ── pont : tableau section 6 ────────────────────────────────────────────────
def pont_licence(tmp_path, publique, texte_licence=None, maintenant=None,
                 vendeur=None):
    chemin = tmp_path / "licence.json"
    if texte_licence:
        licence.ecrire_licence(texte_licence, str(chemin))
    config = {
        "chemin": str(chemin),
        "cle_publique": publique,
        "numero_pc": NUMERO,
        "maintenant": maintenant or datetime(
            2027, 1, 15, tzinfo=timezone.utc),
        "chemin_date": str(tmp_path / "licence-date.bin"),
        "chemin_vendeur": str(tmp_path / "cle-licence.enc"),
        "chemin_registre": str(tmp_path / "registre.enc"),
    }
    if vendeur:
        graine, mot_de_passe = vendeur
        Path(config["chemin_vendeur"]).write_bytes(chiffrer_coffre(
            {"version": 1,
             "cle_secrete": base64.b64encode(graine).decode()},
            mot_de_passe))
    emis = []
    pont = Pont(lambda: None, emis.append, {
        "interpreter": SimpleNamespace(messages=[], system_message=""),
        "configurer": False,
        "planificateur": False,
        "dossier_app": str(tmp_path / "app"),
        "sessions": Sessions(str(tmp_path / "sessions")),
        "parametres": Parametres(str(tmp_path / "app" / "parametres.json")),
        "licence": config,
    })
    return pont, emis


def reponse(emis, identifiant):
    for e in emis:
        if e.get("id") == identifiant:
            return e
    raise AssertionError(f"pas de réponse {identifiant} : {emis}")


def test_pont_sans_licence_tout_refuse_sauf_ecran(tmp_path):
    _, publique = paire()
    pont, emis = pont_licence(tmp_path, publique)
    for i, nom in enumerate(
            ("list_sessions", "settings_get", "settings_set", "send",
             "traduire", "tache_ajouter", "memory_add", "commande_inconnue"),
            start=1):
        pont.traiter_commande({"name": nom, "id": i, "texte": "bonjour"})
        assert reponse(emis, i)["name"] == "erreur", nom
    pont.traiter_commande({"name": "ping", "id": 99})
    assert reponse(emis, 99)["name"] != "erreur"


def test_pont_licence_finie_lecture_oui_travail_non(tmp_path):
    graine, publique = paire()
    texte = licence_annuelle(graine, debut=date(2025, 1, 1))
    pont, emis = pont_licence(tmp_path, publique, texte)
    # Lire / réglages : oui.
    pont.traiter_commande({"name": "list_sessions", "id": 1})
    assert reponse(emis, 1)["name"] != "erreur"
    pont.traiter_commande({"name": "settings_get", "id": 2})
    assert reponse(emis, 2)["name"] != "erreur"
    # Écrire à SAM, traduire, tâche planifiée, créer/modifier : non,
    # avant tout modèle, avec le message de fin.
    for i, nom in enumerate(
            ("send", "traduire", "tache_ajouter", "memory_add",
             "compact", "rename_session"), start=10):
        pont.traiter_commande({"name": nom, "id": i, "texte": "bonjour"})
        rep = reponse(emis, i)
        assert rep["name"] == "erreur", nom
        assert "finie depuis" in rep["message"], nom


def test_pont_licence_valable_tout_passe(tmp_path):
    graine, publique = paire()
    pont, emis = pont_licence(tmp_path, publique, licence_annuelle(graine))
    assert pont.refus_licence("travail") == ""
    pont.traiter_commande({"name": "list_sessions", "id": 1})
    assert reponse(emis, 1)["name"] != "erreur"


# ── vendeur ─────────────────────────────────────────────────────────────────
def test_vendeur_invisible_sans_cle(tmp_path):
    _, publique = paire()
    pont, emis = pont_licence(tmp_path, publique)
    pont.traiter_commande({"name": "licence_vendeur_etat", "id": 1})
    assert reponse(emis, 1)["visible"] is False
    pont.authentifie = True
    pont.traiter_commande({"name": "licence_vendeur_creer", "id": 2,
                           "nom": "Exemple", "numero_pc": NUMERO,
                           "type_licence": "annuelle"})
    assert reponse(emis, 2)["name"] == "erreur"


def test_vendeur_cree_registre_renouvelle_sans_secret(tmp_path):
    graine, publique = paire()
    mot_de_passe = "mot-de-passe-cle-factice-licence"
    pont, emis = pont_licence(tmp_path, publique,
                              vendeur=(graine, mot_de_passe))
    pont.authentifie = True
    pont.traiter_commande({"name": "licence_vendeur_etat", "id": 1})
    assert reponse(emis, 1)["visible"] is True
    # Mauvais mot de passe : refus sans détail.
    pont.traiter_commande({"name": "licence_vendeur_deverrouiller", "id": 2,
                           "password": "faux-mot-de-passe-factice"})
    assert reponse(emis, 2)["name"] == "erreur"
    pont.traiter_commande({"name": "licence_vendeur_deverrouiller", "id": 3,
                           "password": mot_de_passe})
    assert reponse(emis, 3)["deverrouille"] is True
    pont.traiter_commande({"name": "licence_vendeur_creer", "id": 4,
                           "nom": "Exemple", "numero_pc": NUMERO,
                           "type_licence": "annuelle"})
    rep = reponse(emis, 4)
    assert licence.analyser_licence(
        rep["licence"], publique, NUMERO, AUJOURDHUI)["etat"] == "valable"
    assert rep["registre"][0]["nom"] == "Exemple"
    # Registre chiffré sur le PC : le nom n'y est pas en clair.
    brut = (tmp_path / "registre.enc").read_bytes()
    assert b"Exemple" not in brut
    # Renouvellement avant la fin : part de la fin (2028-01-15 + 365 j).
    identifiant = rep["registre"][0]["id"]
    pont.traiter_commande({"name": "licence_vendeur_renouveler", "id": 5,
                           "id_licence": identifiant, "id": 5})
    # Le champ attendu par le pont est « id » de l'entrée, porté par la
    # commande elle-même dans le relais Go ; ici on appelle directement.
    texte = pont._vendeur_renouveler(identifiant)
    verdict = licence.analyser_licence(texte, publique, NUMERO, AUJOURDHUI)
    assert verdict["fin"] == "2029-01-14"
    # Ni mot de passe ni secrète dans les réponses émises.
    tout = json.dumps(emis)
    assert mot_de_passe not in tout
    assert base64.b64encode(graine).decode() not in tout
    assert graine.hex() not in tout


def test_vendeur_cle_secrete_autre_refusee(tmp_path):
    graine, _ = paire()
    _, autre_publique = paire()
    mot_de_passe = "mot-de-passe-cle-factice-autre"
    pont, emis = pont_licence(tmp_path, autre_publique,
                              vendeur=(graine, mot_de_passe))
    pont.authentifie = True
    pont.traiter_commande({"name": "licence_vendeur_deverrouiller", "id": 1,
                           "password": mot_de_passe})
    rep = reponse(emis, 1)
    assert rep["name"] == "erreur"
    assert "ne correspond pas" in rep["message"]


def test_script_creer_cle_refuse_ecrasement(tmp_path):
    # Le script refuse si cle-licence.enc existe déjà, avant tout le reste.
    script = RACINE / "scripts" / "creer-cle-licence.py"
    texte = script.read_text(encoding="utf-8")
    assert "cle-licence.enc" in texte
    assert "getpass" in texte
    # Aucun argument accepté.
    r = subprocess.run([sys.executable, str(script), "argument"],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode != 0


# ── SAM ne touche pas à la licence, Godmode compris ─────────────────────────
@pytest.mark.parametrize("code", [
    "open('cle-licence.enc').read()",
    "open('licence.json','w').write('x')",
    "import licence; licence.creer_licence(a,b,c)",
    "open('MarexGen-Licences/registre.enc').read()",
    "subprocess.run(['python','scripts/creer-cle-licence.py'])",
    "open('src/cle_publique.txt','w').write('x')",
])
def test_sam_refuse_licence(code):
    # Carte d'accord au minimum, et motif protégé dur (Godmode compris,
    # comme le coffre : bridge_securite refuse avant tout accord).
    assert semble_ecriture(code, "python")
    assert code_touche_fichier_protege(code)


def test_date_recente_avec_saut_en_attente(tmp_path, monkeypatch):
    """Go ajoute une 2e ligne (saut en attente) : la date retenue reste lue."""
    from datetime import datetime, timezone
    import licence as module
    monkeypatch.setattr(module, "_dechiffrer_dpapi", lambda brut: brut)
    fichier = tmp_path / "date"
    retenue = datetime(2027, 1, 15, 12, tzinfo=timezone.utc)
    for texte, attendu in (
            ("2027-01-15T12:00:00Z", retenue),
            ("2027-01-15T12:00:00Z\n2099-01-01T12:00:00Z", retenue),
            ("  \n", None), ("abîmé", None)):
        fichier.write_text(texte, encoding="utf-8")
        assert module.lire_date_recente(str(fichier)) == attendu, texte
    # Rien de confirmé encore : date zéro de Go, jamais un blocage.
    fichier.write_text("0001-01-01T00:00:00Z\n2027-01-15T12:00:00Z")
    assert module.lire_date_recente(str(fichier)) < retenue
