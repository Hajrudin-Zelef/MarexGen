"""Lot 19-34 : captures et logs donnés directement au modèle, mode Chat formateur."""
import base64
import re
import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import agent_chat  # noqa: E402
import bridge  # noqa: E402
import bridge_alias  # noqa: E402
import bridge_joints as bj  # noqa: E402
from bridge_patches import appliquer_patches  # noqa: E402
from tests.test_chat_allege import ouvrir, outils  # noqa: E402
from tests.test_classeur import send  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40


def message(texte, *chemins, suffixe=""):
    """Le même bloc que composerMessage (pieces.ts)."""
    lignes = "\n".join(f'- "{c}"{suffixe}' for c in chemins)
    return (f"{texte}\n\n[Fichiers joints par l'utilisateur — ouvre-les et lis-les avant de "
            f"répondre ; si un fichier est illisible, dis-le au lieu d’inventer :\n{lignes}]").strip()


def utilisateur(contenu):
    return {"role": "user", "content": contenu}


def test_bloc_identique_a_celui_de_l_interface():
    source = (RACINE / "win/frontend/src/pieces.ts").read_text(encoding="utf-8")
    assert "[Fichiers joints par l'utilisateur — ouvre-les et lis-les avant de répondre ; " in source
    assert "si un fichier est illisible, dis-le au lieu d’inventer :\\n" in source


def test_separer_bloc_exact_en_fin_seulement():
    assert bj.separer(message("Lis", "C:\\a [1].log", "D:\\b.png")) == (
        "Lis", [("C:\\a [1].log", False), ("D:\\b.png", False)])
    assert bj.separer(message("", "C:\\a.log")) == ("", [("C:\\a.log", False)])
    assert bj.separer(message("x", "C:\\d", suffixe=" (dossier)"))[1] == [("C:\\d", True)]
    colle = message("--- texte copié ---", "C:\\secret.txt") + "\n--- fin du texte copié ---"
    assert bj.separer(colle) == (colle, [])
    assert bj.separer("bonjour") == ("bonjour", [])


@pytest.mark.parametrize("octets, attendu", [
    ("erreur é".encode("utf-8"), "erreur é"), ("erreur é".encode("cp1252"), "erreur é"),
    ("erreur é".encode("utf-16"), "erreur é"), ("erreur é".encode("utf-8-sig"), "erreur é"),
    ("a\r\nb".encode(), "a\nb")])
def test_texte_tous_encodages(tmp_path, octets, attendu):
    f = tmp_path / "journal.log"
    f.write_bytes(octets)
    sortie, images = bj.Joints().etendre([utilisateur(message("Lis", f))])
    assert images == 0 and attendu in sortie[0]["content"]
    assert "fichier joint : journal.log" in sortie[0]["content"]
    assert "ouvre-les" not in sortie[0]["content"]


@pytest.mark.parametrize("encodage", ["utf-8", "utf-16"])
def test_gros_log_debut_et_fin(tmp_path, encodage):
    f = tmp_path / "gros.log"
    f.write_text("DEBUT\n" + "ligne ordinaire é\n" * 60_000 + "PANNE ICI", encoding=encodage)
    texte = bj.Joints().etendre([utilisateur(message("Lis", f))])[0][0]["content"]
    assert "DEBUT" in texte and "PANNE ICI" in texte and "milieu du fichier" in texte
    assert "60000| ligne ordinaire é\nligne ordinaire é\nPANNE" in texte
    assert len(texte) < bj.TEXTE_MAX * 1.25


def test_log_coupe_numeros_de_ligne_justes(tmp_path):
    f = tmp_path / "app.log"
    f.write_text("\n".join(f"ligne {n}" + " x" * 20 for n in range(1, 3001)), encoding="utf-8")
    texte = bj.Joints().etendre([utilisateur(message("Lis", f))])[0][0]["content"]
    reprise = int(re.search(r"reprend à la ligne (\d+)", texte).group(1))
    assert f"{reprise}| ligne {reprise} " in texte and f"ligne {reprise - 1} " not in texte
    for n, vrai in re.findall(r"(?m)^(\d+)\| ligne (\d+) ", texte):
        assert n == vrai
    assert "« N| » ajouté" in texte


def test_code_joint_sans_numeros(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("a = 1\nb = 2\n", encoding="utf-8")
    texte = bj.Joints().etendre([utilisateur(message("Lis", f))])[0][0]["content"]
    assert "a = 1\nb = 2" in texte and "N|" not in texte and "masqués" not in texte


def test_image_jointe_ou_annoncee(tmp_path):
    f = tmp_path / "capture.png"
    f.write_bytes(PNG)
    joints, origine = bj.Joints(), [utilisateur(message("C'est quoi ?", f))]
    sortie, images = joints.etendre(origine)
    texte, image = sortie[0]["content"]
    assert images == 1 and texte["text"].startswith("C'est quoi ?")
    assert image["image_url"]["url"] == "data:image/png;base64," + base64.b64encode(PNG).decode()
    assert isinstance(origine[0]["content"], str)       # la discussion ne bouge pas
    aveugle, images = joints.etendre(origine, images=False)
    assert images == 0 and "tu ne peux pas la voir" in aveugle[0]["content"]


def test_seules_les_dernieres_images_repartent(tmp_path):
    messages = []
    for i in range(6):
        f = tmp_path / f"c{i}.png"
        f.write_bytes(PNG)
        messages.append(utilisateur(message(f"n{i}", f)))
    sortie, images = bj.Joints().etendre(messages)
    assert images == bj.IMAGES_PAR_DEMANDE
    assert [isinstance(m["content"], list) for m in sortie] == [False] * 2 + [True] * 4


def test_refus_et_fichiers_a_ouvrir(tmp_path, monkeypatch):
    monkeypatch.setattr(bj, "IMAGE_MAX", 10)
    grosse, pdf = tmp_path / "g.png", tmp_path / "doc.pdf"
    grosse.write_bytes(PNG)
    pdf.write_bytes(b"%PDF-1.7 texte")
    texte = message("Lis", grosse, pdf, tmp_path / "absent.log", tmp_path / "coffre.enc")
    contenu = bj.Joints().etendre([utilisateur(texte)])[0][0]["content"]
    assert "trop lourde" in contenu and "introuvable" in contenu and "protégé" in contenu
    assert f'- "{pdf}"' in contenu and "avec tes outils" in contenu


def test_cle_dans_un_log_masquee(tmp_path):
    cle = "sk-or-v1-" + "a1b2c3d4" * 8
    f = tmp_path / "app.log"
    f.write_text(f"key={cle}", encoding="utf-8")
    envoye = str(bj.Joints().etendre([utilisateur(message("Lis", f))])[0])
    assert cle not in envoye and "dans le fichier, ils sont en clair" in envoye


def test_meme_demande_identique_puis_relue(tmp_path):
    f = tmp_path / "a.log"
    f.write_text("un", encoding="utf-8")
    joints, m = bj.Joints(), message("Lis", f)
    avant = joints.etendre([utilisateur(m)])
    f.write_text("deux", encoding="utf-8")
    assert joints.etendre([utilisateur(m)]) == avant
    joints.oublier(m)
    assert "deux" in joints.etendre([utilisateur(m)])[0][0]["content"]


# ── envoi au modèle ──────────────────────────────────────────────────────────
def slot(ref):
    fid, label = ref.split("/", 1)
    prefixe = {"deepseek": "deepseek/", "openrouter": "openrouter/"}.get(fid, "openai/")
    s = agent_chat.Slot(label, prefixe + label, {"deepseek": "DeepSeek"}.get(fid, fid), "k",
                        "https://api.exemple")
    s.fournisseur_id = fid
    return s


@pytest.fixture
def flux():
    demandes, erreurs, etat_pont = [], [], {"joints": bj.Joints()}

    def completion(**p):
        demandes.append(p)
        if erreurs:
            raise erreurs.pop(0)
        return [{"choices": [{"delta": {"content": "ok"}}]}]
    patches = appliquer_patches(agent_chat, lambda e: None, etat_pont)

    def lancer(ref, contenu):
        s = slot(ref) if isinstance(ref, str) else ref
        etat = agent_chat.Etat([s], None)
        return list(agent_chat._flux_modele(
            types.SimpleNamespace(completion=completion),
            {"messages": [utilisateur(contenu)]}, s, etat))
    yield types.SimpleNamespace(lancer=lancer, demandes=demandes, erreurs=erreurs, etat=etat_pont)
    patches["desappliquer"]()


def test_deepseek_direct_recoit_vraiment_l_image(flux, tmp_path):
    f = tmp_path / "c.png"
    f.write_bytes(PNG)
    flux.lancer("deepseek/deepseek-flash", message("Vois", f))
    assert flux.demandes[0]["model"] == "openai/deepseek-flash"
    assert flux.demandes[0]["messages"][0]["content"][1]["type"] == "image_url"
    flux.lancer("deepseek/deepseek-flash", "sans image")
    assert flux.demandes[1]["model"] == "deepseek/deepseek-flash"


def test_modele_qui_refuse_les_images_rappele_sans(flux, tmp_path):
    f = tmp_path / "c.png"
    f.write_bytes(PNG)
    flux.erreurs.append(ValueError("No endpoints found that support image input"))
    s = slot("openrouter/autre/modele")
    assert flux.lancer(s, message("Vois", f))
    assert len(flux.demandes) == 2 and isinstance(flux.demandes[1]["messages"][0]["content"], str)
    flux.lancer(s, message("Vois", f))
    assert len(flux.demandes) == 3
    flux.erreurs.append(ValueError("clé refusée"))
    with pytest.raises(ValueError, match="clé refusée"):
        flux.lancer("opencode/minimax-m3", message("Vois", f))
    assert len(flux.demandes) == 4


def test_agent_garde_le_chemin(flux, tmp_path):
    f = tmp_path / "c.png"
    f.write_bytes(PNG)
    flux.etat["joints"] = None
    flux.lancer("deepseek/deepseek-flash", message("Vois", f))
    assert flux.demandes[0]["messages"][0]["content"] == message("Vois", f)
    assert flux.demandes[0]["model"] == "deepseek/deepseek-flash"


def test_chaine_images_pro_vers_flash():
    pro, m3, hy4, flash = map(slot, (
        "deepseek/deepseek-v4-pro", "opencode/minimax-m3", "openrouter/tencent/hy4",
        "deepseek/deepseek-flash"))
    assert bridge_alias.chaine_images([pro, m3, hy4, flash], [pro, m3, hy4]) == [flash, m3, hy4]
    assert bridge_alias.chaine_images([pro, m3], [pro, m3]) == [m3]
    assert bridge_alias.chaine_images([pro], [pro]) == [pro]
    assert bridge_alias.chaine_images([m3, flash], [m3]) == [m3]


class FauxPont:
    _preparer_joints = bridge.Pont._preparer_joints

    def __init__(self, mode, *slots):
        self.mode_tour, self.joints, self.etat_pont, self.emis = mode, bj.Joints(), {}, []
        self.emettre = self.emis.append
        self.etat = types.SimpleNamespace(
            slots=list(slots), chaine_alias=list(slots[:2]), nom_alias="Samagent pro")


def test_image_en_pro_un_autre_repond_et_le_dit(tmp_path):
    f = tmp_path / "c.png"
    f.write_bytes(PNG)
    pro, m3, flash = map(slot, (
        "deepseek/deepseek-v4-pro", "opencode/minimax-m3", "deepseek/deepseek-flash"))
    p = FauxPont("chat", pro, m3, flash)
    p._preparer_joints(message("Vois", f))
    assert p.etat.chaine_alias == [flash, m3] and p.etat.slots == [flash, m3, pro]
    assert p.emis[0]["texte"].startswith("Samagent pro ne voit pas les images")
    for mode, texte in (("chat", "Bonjour"), ("agent", message("Vois", f))):
        p = FauxPont(mode, pro, m3, flash)
        p._preparer_joints(texte)
        assert p.etat.chaine_alias == [pro, m3] and not p.emis
        assert (p.etat_pont["joints"] is None) == (mode == "agent")


# ── pont ─────────────────────────────────────────────────────────────────────
def test_chat_formateur_et_joint_sans_outils(tmp_path):
    f = tmp_path / "c.log"
    f.write_text("panne", encoding="utf-8")
    p, modele = ouvrir(tmp_path)
    _, depuis = send(p, message("Explique cette panne", f), 2)
    assert "- " + bridge.CONSIGNE_FORMATEUR in modele.systemes[0]
    assert "passent avant les consignes générales" in bridge.CONSIGNE_FORMATEUR
    assert not outils(modele.systemes[0])           # le log part déjà : pas d'outil à charger
    pdf = tmp_path / "d.pdf"
    pdf.write_bytes(b"%PDF-1.7")
    send(p, message("Et celui-ci", pdf), 3, depuis=depuis)
    assert outils(modele.systemes[1])
    p.fermer()


def test_agent_sans_formateur_ni_joints(tmp_path):
    p, modele = ouvrir(tmp_path, mode="agent")
    send(p, "Bonjour", 2)
    assert "MODE CHAT" not in modele.systemes[0]
    p.fermer()
