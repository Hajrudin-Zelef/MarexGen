"""Lot 19-2 (partie B) : src/outils.py — ordre de recherche, état
partagé abîmé ou piégé ignoré, chemins actuels inchangés, PATH de
Filee, refus pour SAM. Aucun vrai outil n'est lancé."""

import json
import os
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import bridge_autorisations
import bridge_browse
import bridge_securite
import fichiers_office
import media
import outils
import sites


@pytest.fixture()
def pc(tmp_path, monkeypatch):
    """PC factice : LOCALAPPDATA et C:\\Outils dans tmp, PATH vide."""
    local = tmp_path / "Local"
    (local / "MarexGen").mkdir(parents=True)
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "Maison"))
    monkeypatch.setenv("PATH", str(tmp_path / "vide"))
    for var in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(outils, "BASE_OUTILS", str(tmp_path / "OutilsC"))
    return tmp_path


def poser(chemin):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(b"faux programme")
    chemin.chmod(0o755)
    return str(chemin)


def ecrire_etat(pc, donnees):
    fichier = pc / "Local" / "MarexGen" / "outils.json"
    if isinstance(donnees, str):
        fichier.write_text(donnees, encoding="utf-8")
    else:
        fichier.write_text(json.dumps(donnees), encoding="utf-8")
    return fichier


def entree(chemin):
    return {"chemin": chemin, "version": "1", "origine": "tools",
            "date": "2026-12-28T00:00:00Z"}


# ── ordre de recherche ───────────────────────────────────────────────────
def test_ordre_actuel_puis_etat_puis_dossiers(pc, monkeypatch):
    programmes = pc / "Local" / "Programs" / "Outils" / "vlc" / "vlc.exe"
    poser(programmes)
    assert outils.chemin("vlc") == str(programmes)

    coutils = pc / "OutilsC" / "vlc" / "vlc.exe"
    poser(coutils)
    assert outils.chemin("vlc") == str(coutils)

    etat = poser(pc / "ailleurs" / "vlc.exe")
    ecrire_etat(pc, {"outils": {"vlc": entree(etat)}})
    assert outils.chemin("vlc") == etat

    # Façon actuelle (PATH) : prioritaire sur tout, comme avant.
    actuel = poser(pc / "bin" / "vlc")
    monkeypatch.setenv("PATH", str(pc / "bin"))
    assert outils.chemin("vlc") == actuel
    assert media.chemin_vlc() == actuel


def test_hex_emplacement_normal_seulement(pc):
    poser(pc / "OutilsC" / "Hex" / "hex.exe")
    poser(pc / "Local" / "Programs" / "Outils" / "Hex" / "hex.exe")
    assert outils.chemin("hex") is None
    normal = poser(pc / "Roaming" / "hex" / "bin" / "hex.com")
    assert outils.chemin("hex") == normal
    etat = poser(pc / "Hex" / "hex.com")
    ecrire_etat(pc, {"outils": {"hex": entree(etat)}})
    assert outils.chemin("hex") == etat


def test_browse_et_hex_ajoutes_au_path_de_ce_processus(pc):
    import os
    avant = os.environ["PATH"]
    outils.completer_path()
    assert os.environ["PATH"] == avant          # rien à ajouter
    browse = poser(pc / "Maison" / ".local" / "bin" / "browse.exe")
    hex_ = poser(pc / "Roaming" / "hex" / "bin" / "hex.com")
    outils.completer_path()
    outils.completer_path()                     # jamais deux fois
    assert os.environ["PATH"].split(os.pathsep) == [
        avant, os.path.dirname(browse), os.path.dirname(hex_)]


def test_ffmpeg_dans_bin(pc):
    attendu = poser(pc / "OutilsC" / "ffmpeg" / "bin" / "ffmpeg.exe")
    assert outils.chemin("ffmpeg") == attendu


def test_dossiers_des_neuf(pc):
    attendus = {
        "browse": ("Browse", "browse.exe"), "vlc": ("vlc", "vlc.exe"),
        "filee": ("Filee", "Filee.exe"), "ffmpeg": ("ffmpeg", "ffmpeg.exe"),
        "mpc-hc": ("MPC-HC", "mpc-hc64.exe"),
        "wordcraft": ("Wordcraft", "wordcraft.exe"),
        "gridcraft": ("Gridcraft", "gridcraft.exe"),
        "pdfcraft": ("Pdfcraft", "pdfcraft.exe"),
    }
    for id_, (dossier, programme) in attendus.items():
        chemin = poser(pc / "OutilsC" / dossier / programme)
        assert outils.chemin(id_) == chemin, id_
    assert outils.chemin("inconnu") is None


# ── état partagé : donnée non sûre ───────────────────────────────────────
def test_etat_abime_ignore(pc):
    poser(pc / "OutilsC" / "Browse" / "browse.exe")
    for contenu in ("pas du json", "[]", '{"outils": []}',
                    '{"outils": {"browse": "texte"}}',
                    '{"outils": {"browse": {"chemin": 42}}}'):
        ecrire_etat(pc, contenu)
        assert outils.chemin("browse") == str(
            pc / "OutilsC" / "Browse" / "browse.exe"), contenu


def test_etat_piege_ignore(pc):
    vrai = poser(pc / "ailleurs" / "browse.exe")
    pieges = [
        "browse.exe",                                   # relatif
        "../ailleurs/browse.exe",                       # relatif piégé
        str(pc / "ailleurs" / "autre.exe"),             # mauvais programme
        str(pc / "ailleurs" / "browse.exe") + " ",      # (espace : toléré)
        str(pc / "absent" / "browse.exe"),              # inexistant
        r"\\serveur\partage\browse.exe",                # partage réseau
        '"' + vrai + '"',                               # guillemets
        vrai + "\nrm -rf",                              # injection
    ]
    poser(pc / "ailleurs" / "autre.exe")
    for piege in pieges:
        ecrire_etat(pc, {"outils": {"browse": entree(piege)}})
        trouve = outils.chemin("browse")
        if piege.strip() == vrai:
            assert trouve == vrai
        else:
            assert trouve is None, piege


def test_etat_valide_reconnu(pc):
    chemin = poser(pc / "copie" / "Filee.exe")
    ecrire_etat(pc, {"outils": {"filee": {
        "chemin": chemin, "version": "2", "origine": "copie",
        "date": "2026-12-28T00:00:00Z"}}})
    assert outils.chemin("filee") == chemin


# ── chemins actuels inchangés ────────────────────────────────────────────
def test_chemins_actuels_inchanges(pc, monkeypatch):
    # VLC/MPC/Browse dans le PATH : mêmes chemins qu'avant le lot,
    # même si l'état partagé et les dossiers Outils disent autre chose.
    bin_ = pc / "bin"
    vlc = poser(bin_ / "vlc")
    mpc = poser(bin_ / "mpc-hc64")
    browse = poser(bin_ / "browse")
    monkeypatch.setenv("PATH", str(bin_))
    ecrire_etat(pc, {"outils": {
        "vlc": entree(poser(pc / "x" / "vlc.exe")),
        "browse": entree(poser(pc / "x" / "browse.exe"))}})
    poser(pc / "OutilsC" / "MPC-HC" / "mpc-hc64.exe")
    assert media.chemin_vlc() == vlc
    assert media.chemin_mpc() == mpc
    assert sites._browse_present() is True
    assert outils.chemin("browse") == browse


def test_browse_hors_path_reconnu(pc):
    chemin = poser(pc / "OutilsC" / "Browse" / "browse.exe")
    assert sites._browse_present() is True
    statut = bridge_browse.statut_browse(
        executer=lambda *a, **k: type("R", (), {"returncode": 0})())
    assert statut["installe"] is True and statut["relais"] is True
    lignes = bridge_browse.consignes_browse(
        browse={"installe": True}, chemin_browse=chemin)
    texte = "\n".join(lignes)
    assert f'"{chemin}" navigate' in texte
    assert "`browse navigate" not in texte


def test_consignes_navigateur_chemin_complet(pc):
    lignes = bridge_browse.consignes_browse(
        navigateur="chromium", browse={"installe": False})
    texte = "\n".join(lignes)
    assert bridge_browse.CHEMIN_NAVIGATEUR in texte
    assert "import navigateur" in texte
    assert "navigateur.ouvrir" in texte
    assert "outil-manquant" in texte


# ── état pour la page Outils ─────────────────────────────────────────────
def test_etat_neuf_outils(pc):
    poser(pc / "OutilsC" / "vlc" / "vlc.exe")
    etat = outils.etat()
    assert [o["id"] for o in etat] == [
        "hex", "browse", "vlc", "filee", "ffmpeg", "mpc-hc",
        "wordcraft", "gridcraft", "pdfcraft"]
    par_id = {o["id"]: o for o in etat}
    assert par_id["vlc"]["etat"] == "Prêt" and par_id["vlc"]["pret"]
    assert par_id["hex"]["etat"] == "Manque" and not par_id["hex"]["pret"]
    assert all(o["usage"] for o in etat)
    assert outils.phrase_manquant("vlc") == \
        "Il manque VLC, qui sert à lire les vidéos et la musique"


# ── Filee : repli outils + PATH ffmpeg du seul processus ─────────────────
def test_filee_depuis_outils_jamais_la_fenetre(pc, monkeypatch, tmp_path):
    donnees = tmp_path / "donnees"
    donnees.mkdir()
    monkeypatch.setattr(fichiers_office, "dossier_donnees",
                        lambda: str(donnees))
    dossier = pc / "OutilsC" / "Filee"
    poser(dossier / "Filee.exe")
    assert fichiers_office._trouver_filee() is None   # fenêtre seule
    cli = poser(dossier / "filee-cli.exe")
    assert fichiers_office._trouver_filee() == cli


def test_filee_reglage_prioritaire(pc, monkeypatch, tmp_path):
    donnees = tmp_path / "donnees"
    donnees.mkdir()
    monkeypatch.setattr(fichiers_office, "dossier_donnees",
                        lambda: str(donnees))
    choisi = pc / "choisi"
    cli_choisi = poser(choisi / "filee-cli.exe")
    poser(pc / "OutilsC" / "Filee" / "Filee.exe")
    poser(pc / "OutilsC" / "Filee" / "filee-cli.exe")
    (donnees / "parametres.json").write_text(
        json.dumps({"filee_dossier": str(choisi)}), encoding="utf-8")
    assert fichiers_office._trouver_filee() == cli_choisi


def test_path_filee_ffmpeg_seul_processus(pc, monkeypatch):
    ffmpeg = poser(pc / "OutilsC" / "ffmpeg" / "ffmpeg.exe")
    env = fichiers_office._env_filee()
    assert env is not None
    assert env["PATH"].split(os.pathsep)[0] == str(Path(ffmpeg).parent)
    assert os.environ["PATH"] == str(pc / "vide")     # parent inchangé

    captures = {}

    class FauxProcessus:
        pid = 12345
        returncode = 0

        def communicate(self, timeout=None):
            return "{}", ""

    def faux_popen(args, **kwargs):
        captures.update(kwargs)
        return FauxProcessus()

    monkeypatch.setattr(fichiers_office, "_executeur_filee", None)
    monkeypatch.setattr(fichiers_office.subprocess, "Popen", faux_popen)
    code, _, _ = fichiers_office._executer_filee(["filee-cli", "version"], 5)
    assert code == 0
    assert captures["env"]["PATH"].split(os.pathsep)[0] == \
        str(Path(ffmpeg).parent)


def test_path_filee_sans_ffmpeg_inchange(pc):
    assert fichiers_office._env_filee() is None


# ── SAM refusé ───────────────────────────────────────────────────────────
def test_cli_lecture_seule(capsys):
    assert outils.main(["etat"]) == 0
    assert outils.main(["chemin", "vlc"]) == 0
    for argv in (["installer"], ["lancer", "vlc"], ["ecrire"],
                 ["chemin"], ["chemin", "inconnu"], []):
        assert outils.main(argv) == 2, argv
    capsys.readouterr()


def test_aucune_fonction_ecriture():
    noms = [n for n in dir(outils) if not n.startswith("__")]
    interdits = ("ecrire", "installer", "lancer", "supprimer",
                 "telecharger", "enregistrer", "creer")
    assert not [n for n in noms
                if any(m in n.lower() for m in interdits)]


def test_sam_refuse_outils_json_et_tools():
    for code in (
        "open(r'C:\\Users\\x\\AppData\\Local\\MarexGen\\outils.json', 'w')",
        "import subprocess; subprocess.run(['MarexGen-Tools.exe'])",
        "subprocess.run([r'C:\\Outils\\marexgen_tools.exe'])",
        "os.system('marexgen tools')",
        "print(open('outils.json').read())",
    ):
        assert bridge_securite.code_touche_fichier_protege(code), code
        assert bridge_autorisations.semble_ecriture(code), code
    # Lecture de l'état par la CLI : pas une écriture.
    lecture = ("import subprocess, sys; print(subprocess.run("
               "[sys.executable, 'src/outils.py', 'etat'], "
               "capture_output=True, text=True).stdout)")
    assert not bridge_securite.code_touche_fichier_protege(lecture)
    assert bridge_autorisations.semble_ecriture(lecture) is False
    ecriture = "subprocess.run([sys.executable, 'src/outils.py', 'installer'])"
    assert bridge_autorisations.semble_ecriture(ecriture) is True
