"""Lot 18-2 F : signature et cachet — page dédiée, pose sur les
documents (tous types, Word et PDF), sécurité SAM.

Images de test fabriquées ici (aucun nom réel, fausses données) : un
trait bleu sur fond transparent pour la signature, un rectangle rouge
semi-transparent pour le cachet.
"""

import base64
import binascii
import copy
import hashlib
import json
import os
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import documents  # noqa: E402
import documents_suivi  # noqa: E402
import documents_word  # noqa: E402
from bridge_autorisations import analyser_action_sensible  # noqa: E402
from bridge_securite import code_touche_fichier_protege  # noqa: E402


@pytest.fixture()
def donnees(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "data"))
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    documents.assurer_dossiers(2027)
    # Comme lancé par l'écran : clé de l'app et son empreinte sur le disque.
    monkeypatch.setenv("MAREXGEN_CLE_APPLI", "cle-de-test")
    Path(documents.dossier_signature_cachet(), "appli.sha256").write_text(
        hashlib.sha256(b"cle-de-test").hexdigest(), encoding="ascii")
    return tmp_path / "data"


def _morceau(genre, contenu):
    return (struct.pack(">I", len(contenu)) + genre + contenu
            + struct.pack(">I", binascii.crc32(genre + contenu) & 0xFFFFFFFF))


def png_test(largeur=400, hauteur=120, rgba=(29, 63, 174, 255),
             morceaux_en_plus=()):
    """PNG RGBA uni, avec morceaux annexes éventuels (données cachées)."""
    brut = b"".join(b"\x00" + bytes(rgba) * largeur for _ in range(hauteur))
    return (b"\x89PNG\r\n\x1a\n"
            + _morceau(b"IHDR", struct.pack(
                ">IIBBBBB", largeur, hauteur, 8, 6, 0, 0, 0))
            + b"".join(_morceau(g, c) for g, c in morceaux_en_plus)
            + _morceau(b"IDAT", zlib.compress(brut))
            + _morceau(b"IEND", b""))


def enregistrer(genre="signature", octets=None, **kw):
    if octets is None:
        octets = png_test() if genre == "signature" else png_test(
            300, 200, (176, 48, 58, 200))
    return documents.signature_cachet_enregistrer({
        "genre": genre,
        "image": "data:image/png;base64,"
                 + base64.b64encode(octets).decode(),
        **kw,
    })


def enregistrer_les_deux():
    enregistrer("signature")
    enregistrer("cachet")


def medias_docx(chemin):
    with zipfile.ZipFile(chemin) as z:
        noms = z.namelist()
        xml = z.read("word/document.xml").decode("utf-8")
    return noms, xml


# ── enregistrement : une signature, un cachet, confirmations, largeur ──────
def test_enregistrer_lire_remplacer_supprimer(donnees):
    etat = enregistrer()
    assert etat["signature"]["present"] and not etat["cachet"]["present"]
    assert etat["signature"]["largeur_mm"] == 45
    assert etat["signature"]["image"].startswith("data:image/png;base64,")
    chemin = donnees / "documents" / "signature-cachet" / "signature.png"
    assert chemin.is_file()
    # Remplacer sans confirmation : refusé, l'ancienne reste.
    with pytest.raises(documents.Erreur, match="confirme le remplacement"):
        enregistrer(octets=png_test(rgba=(0, 0, 0, 255)))
    etat = enregistrer(octets=png_test(rgba=(0, 0, 0, 255)),
                       confirme_remplacer=True, largeur_mm=60)
    assert etat["signature"]["largeur_mm"] == 60
    # Largeur bornée 20..90 mm.
    etat = documents.signature_cachet_largeur(
        {"genre": "signature", "largeur_mm": 500})
    assert etat["signature"]["largeur_mm"] == 90
    etat = documents.signature_cachet_largeur(
        {"genre": "signature", "largeur_mm": 2})
    assert etat["signature"]["largeur_mm"] == 20
    # Supprimer sans accord : refusé ; avec accord : parti.
    with pytest.raises(documents.Erreur, match="accord demandé"):
        documents.signature_cachet_supprimer({"genre": "signature"})
    etat = documents.signature_cachet_supprimer(
        {"genre": "signature", "confirme": True})
    assert not etat["signature"]["present"] and not chemin.exists()


def test_png_reecrit_sans_donnees_cachees(donnees):
    sale = png_test(morceaux_en_plus=[
        (b"tEXt", b"GPS\x00lieu-secret-exemple"),
        (b"tIME", struct.pack(">HBBBBB", 2027, 1, 1, 0, 0, 0)),
    ])
    enregistrer(octets=sale)
    chemin = donnees / "documents" / "signature-cachet" / "signature.png"
    octets = chemin.read_bytes()
    assert b"lieu-secret-exemple" not in octets
    genres, position = [], 8
    while position + 8 <= len(octets):
        longueur = struct.unpack(">I", octets[position:position + 4])[0]
        genres.append(octets[position + 4:position + 8])
        position += 12 + longueur
    assert genres == [b"IHDR", b"IDAT", b"IEND"]


@pytest.mark.parametrize("octets,message", [
    (b"ceci n'est pas une image", "vraie image"),
    (b"\xff\xd8\xff\xe0" + b"\x00" * 40, "JPEG"),
    (png_test(3000, 10), "trop grande"),
    (png_test(2000, 1500), "trop grande"),
    (png_test(rgba=(0, 0, 0, 0)), "vide"),
])
def test_images_refusees_message_clair(donnees, octets, message):
    with pytest.raises(documents.Erreur, match=message):
        enregistrer(octets=octets)
    assert not documents.signature_cachet_lire()["signature"]["present"]


def test_image_abimee_refusee(donnees):
    bon = bytearray(png_test())
    bon[-20] ^= 0xFF                       # données IDAT abîmées
    with pytest.raises(documents.Erreur, match="abîmée"):
        enregistrer(octets=bytes(bon))
    with pytest.raises(documents.Erreur, match="abîmée|incomplet"):
        enregistrer(octets=png_test()[:40])


# ── pose sur les documents : tous types, signature/cachet/les deux ─────────
@pytest.mark.parametrize("type_doc", list(documents.TYPES))
@pytest.mark.parametrize("signature,cachet", [
    (True, False), (False, True), (True, True), (False, False),
])
def test_pose_tous_types_word(donnees, type_doc, signature, cachet):
    enregistrer_les_deux()
    r = documents.creer_document(
        type_doc, copy.deepcopy(documents.TYPES[type_doc]["exemple"]),
        formats={"word"}, signature=signature, cachet=cachet)
    assert r["signe"] == {"signature": signature, "cachet": cachet}
    noms, xml = medias_docx(r["chemin_word"])
    assert ("word/media/signature.png" in noms) is signature
    assert ("word/media/cachet.png" in noms) is cachet
    assert xml.count("<wp:anchor") == int(signature) + int(cachet)
    if cachet:
        assert 'behindDoc="1"' in xml      # cachet derrière la signature
    # Jamais dans la case du client : dans le tableau des signatures,
    # les ancres sont dans la première case (notre côté) et nulle part
    # ailleurs du tableau. Sans bloc : bas à droite du contenu.
    if signature or cachet:
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
              "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"}
        racine = ET.fromstring(xml)
        if type_doc in ("rapport", "reunion"):
            ancres = racine.findall(".//wp:anchor", ns)
            assert len(ancres) == int(signature) + int(cachet)
            for ancre in ancres:
                x = int(ancre.find(
                    "wp:positionH/wp:posOffset", ns).text) / 36000
                assert x > 60          # bas à droite du contenu
        else:
            tableaux = racine.findall(".//w:tbl", ns)
            tableau = next(
                t for t in tableaux
                if t.findall(".//wp:anchor", ns))
            cases = tableau.findall("./w:tr/w:tc", ns)
            assert len(cases[0].findall(".//wp:anchor", ns)) == \
                int(signature) + int(cachet)
            for autre in cases[1:]:
                assert not autre.findall(".//wp:anchor", ns)


@pytest.mark.parametrize("type_doc", list(documents.TYPES))
def test_pose_html_pdf_memes_poses(donnees, monkeypatch, type_doc):
    """Le PDF vient du même HTML : mêmes images, mêmes poses en mm."""
    enregistrer_les_deux()
    pages_html = []

    def faux_pdf(page_html, sortie, *a, **kw):
        pages_html.append(page_html)
        Path(sortie).write_bytes(
            b"%PDF-1.4\n1 0 obj<</Type /Page>>endobj\n%%EOF")

    monkeypatch.setattr(documents, "generer_pdf_document", faux_pdf)
    monkeypatch.setattr(documents_word, "generer_pdf_document", faux_pdf)
    monkeypatch.setattr(documents_suivi, "generer_pdf_document", faux_pdf)
    r = documents.creer_document(
        type_doc, copy.deepcopy(documents.TYPES[type_doc]["exemple"]),
        formats={"word", "pdf"}, signature=True, cachet=True)
    assert r["chemin_pdf"] and documents.compter_pages_pdf(
        Path(r["chemin_pdf"]).read_bytes()) == 1
    html = pages_html[0]
    assert 'data-genre="signature"' in html
    assert 'data-genre="cachet"' in html
    assert "z-index:2" in html and "z-index:1" in html
    if type_doc in ("rapport", "reunion"):
        assert "zone-signature-cachet" in html
    else:
        assert "cellule-signatures" in html
    # Aperçu pendant la saisie : signé seulement si la case est cochée.
    apercu = documents.apercu_donnees(
        type_doc, {**copy.deepcopy(documents.TYPES[type_doc]["exemple"]),
                   "_signature": True})
    assert 'data-genre="signature"' in apercu["html"]
    assert 'data-genre="cachet"' not in apercu["html"]
    apercu = documents.apercu_donnees(
        type_doc, copy.deepcopy(documents.TYPES[type_doc]["exemple"]))
    assert "data-genre=" not in apercu["html"]


def test_excel_devis_signe(donnees):
    enregistrer_les_deux()
    r = documents.creer_document(
        "devis", copy.deepcopy(documents.TYPES["devis"]["exemple"]),
        formats={"excel"}, signature=True, cachet=True)
    with zipfile.ZipFile(r["chemin_excel"]) as z:
        medias = [n for n in z.namelist() if n.startswith("xl/media/")]
    assert len(medias) == 2


def test_sans_geste_rien_nest_signe(donnees):
    enregistrer_les_deux()
    # Nouveau document sans case cochée, vierge, exemple : jamais signé.
    for kwargs in ({}, {"vierge": True}, {"exemple": True}):
        r = documents.creer_document(
            "devis", copy.deepcopy(documents.TYPES["devis"]["exemple"]),
            formats={"word"}, signature=True, cachet=True, **kwargs) \
            if kwargs else documents.creer_document(
                "devis", copy.deepcopy(documents.TYPES["devis"]["exemple"]),
                formats={"word"})
        noms, _ = medias_docx(r["chemin_word"])
        assert "word/media/signature.png" not in noms
        assert r["signe"] == {"signature": False, "cachet": False}


def test_nouvelle_version_et_duplication_sans(donnees):
    enregistrer_les_deux()
    r1 = documents.creer_document(
        "devis", copy.deepcopy(documents.TYPES["devis"]["exemple"]),
        formats={"word"}, signature=True, cachet=True)
    assert r1["signe"]["signature"]
    # Modifier (nouvelle version) sans recocher : sans signature.
    r2 = documents.creer_document(
        "devis", {"_base": r1["chemin_json"]}, formats={"word"})
    noms, _ = medias_docx(r2["chemin_word"])
    assert "word/media/signature.png" not in noms
    assert r2["signe"] == {"signature": False, "cachet": False}
    # Dupliquer : les données rouvertes ne portent aucun drapeau.
    ouvert = documents.document_ouvrir(r1["chemin_json"])
    assert "_signature" not in ouvert["donnees"]
    assert ouvert["signe"] == {"signature": False, "cachet": False}
    r3 = documents.creer_document("devis", ouvert["donnees"],
                                  formats={"word"})
    noms, _ = medias_docx(r3["chemin_word"])
    assert "word/media/cachet.png" not in noms
    # Brouillon : jamais de drapeau gardé.
    brouillon = documents.brouillon_ecrire({
        "type": "devis",
        "donnees": {"client": {"nom": "Client Exemple"},
                    "_signature": True, "_cachet": True},
    })["brouillon"]
    assert "_signature" not in brouillon["donnees"]
    # Liste : petite marque sur les signés seulement.
    liste = documents.liste_documents()["documents"]
    marques = {d["numero"]: d["signe"] for d in liste}
    assert marques[r1["numero"]]["signature"]
    assert not marques[r2["numero"]]["signature"]


def test_image_supprimee_ou_abimee_genere_sans_et_le_dit(donnees):
    enregistrer("signature")
    chemin = donnees / "documents" / "signature-cachet" / "signature.png"
    chemin.write_bytes(b"abime")
    r = documents.creer_document(
        "devis", copy.deepcopy(documents.TYPES["devis"]["exemple"]),
        formats={"word"}, signature=True)
    assert r["signe"] == {"signature": False, "cachet": False}
    assert any("généré sans la signature" in a
               for a in r["avertissements"])
    chemin.unlink()
    r = documents.creer_document(
        "devis", copy.deepcopy(documents.TYPES["devis"]["exemple"]),
        formats={"word"}, signature=True, cachet=True)
    assert r["signe"] == {"signature": False, "cachet": False}
    assert len([a for a in r["avertissements"]
                if "généré sans" in a]) == 2


# ── sécurité : SAM, Godmode, journaux, exports ──────────────────────────────
def test_sam_carte_obligatoire_meme_godmode():
    code = ('donnees = {"client": {"nom": "Client Exemple"}, '
            '"_signature": True}\n'
            'subprocess.run([python, script, "creer", "devis"], '
            'input=json.dumps(donnees))')
    raison, extrait = analyser_action_sensible(code, "python")
    assert raison == "signature ou cachet sur un document"
    assert "_signature" in extrait
    code_cachet = 'd = {"_cachet": True}'
    assert analyser_action_sensible(code_cachet, "python")[0] == raison
    # Sans demande de signature : pas d'action sensible ajoutée.
    assert analyser_action_sensible(
        'd = {"client": {"nom": "Client Exemple"}}', "python") == ("", "")


def test_sam_ne_lit_jamais_les_images():
    for code in (
        "open('data/documents/signature-cachet/signature.png', 'rb')",
        "subprocess.run([python, 'documents.py', 'signature-cachet-lire'])",
        "open('word/media/signature.png', 'rb')",
        "shutil.copy('cachet.png', 'ailleurs.png')",
    ):
        assert code_touche_fichier_protege(code), code
    assert not code_touche_fichier_protege(
        'd = {"_signature": True}')       # signer passe par la carte


def test_aucune_image_dans_exports_et_messages(donnees):
    enregistrer_les_deux()
    image_b64 = documents.signature_cachet_lire()["signature"]["image"]
    corps = image_b64.split(",", 1)[1][:60]
    # Export de thème/modèles : aucune image, aucun contenu.
    export = json.dumps(documents.exporter_theme())
    assert corps not in export and "signature-cachet" not in export
    # Réglages, liste, formulaire : rien non plus.
    for sortie in (documents.reglages_lire(), documents.liste_documents(),
                   documents.formulaire_document("devis")):
        assert corps not in json.dumps(sortie)
    # Recherche automatique dans le code livré : les commandes de la
    # page ne sont ni dans la consigne SAM ni journalisées.
    for nom in ("bridge.py", "bridge_consignes.py", "bridge_pont_commun.py",
                "bridge_pont_accords.py", "bridge_pont_sessions.py",
                "bridge_pont_licence.py", "bridge_pont_modeles.py",
                "bridge_pont_corpus.py", "bridge_pont_consignes.py",
                "bridge_pont_collectes.py"):
        bridge = (RACINE / "src" / nom).read_text(encoding="utf-8")
        assert "signature-cachet-lire" not in bridge
        assert "signature-cachet-enregistrer" not in bridge
    # Aucun journal : documents.py n'importe pas logging et les
    # fonctions signature n'écrivent rien sur la sortie standard.
    texte = "\n".join(
        p.read_text(encoding="utf-8")
        for p in sorted((RACINE / "src").glob("documents*.py")))
    assert "import logging" not in texte
    section = texte.split("# ── signature et cachet")[1].split(
        "# ── réglages et modèles")[0]
    assert "print(" not in section


def test_cli_signature_cachet(donnees, monkeypatch, capsys):
    import io
    charge = json.dumps({
        "genre": "cachet",
        "image": "data:image/png;base64," + base64.b64encode(
            png_test(300, 200, (176, 48, 58, 200))).decode(),
    }).encode()
    monkeypatch.setattr(sys, "stdin", type(
        "Entree", (), {"buffer": io.BytesIO(charge)})())
    assert documents.main(["signature-cachet-enregistrer"]) == 0
    sortie = json.loads(capsys.readouterr().out)
    assert sortie["cachet"]["present"]
    assert documents.main(["signature-cachet-lire"]) == 0
    assert json.loads(capsys.readouterr().out)["cachet"]["present"]


def _enregistrer_signature():
    documents.signature_cachet_enregistrer({
        "genre": "signature",
        "image": base64.b64encode(png_test()).decode()})


def test_sans_preuve_ni_signature_ni_image(donnees, monkeypatch):
    """Quelle que soit l'écriture du code, sans la clé de l'app ni l'accord
    donné sur la carte : document non signé, aucune image rendue."""
    import bridge
    _enregistrer_signature()
    exemple = documents.TYPES["devis"]["exemple"]

    def creer(**plus):
        return documents.creer_document(
            "devis", {**copy.deepcopy(exemple), **plus}, formats=["word"])
    assert creer(_signature=True)["signe"]["signature"] is True
    for fausse in ("", "autre"):
        monkeypatch.setenv("MAREXGEN_CLE_APPLI", fausse)
        r = creer(_signature=True)
        assert r["signe"] == {"signature": False, "cachet": False}
        assert any("accord" in a for a in r["avertissements"])
    for interdit in (documents.signature_cachet_lire,
                     lambda: documents.signature_cachet_supprimer(
                         {"genre": "signature", "confirme": True})):
        with pytest.raises(documents.Erreur, match="réservé"):
            interdit()
    # Accord sur la carte : un document, une seule fois ; jamais l'aperçu.
    bridge.noter_accord_signature()
    assert "base64," not in documents.apercu_donnees(
        "devis", {**copy.deepcopy(exemple), "_signature": True})["html"]
    assert creer(_signature=True)["signe"]["signature"] is True
    assert creer(_signature=True)["signe"]["signature"] is False
    # Accord trop vieux : refusé et consommé.
    bridge.noter_accord_signature()
    accord = Path(documents.dossier_signature_cachet(), "accord")
    os.utime(accord, (0, 0))
    assert creer(_signature=True)["signe"]["signature"] is False
    assert not accord.exists()


def test_carte_quelle_que_soit_l_ecriture():
    for code in ('d["_signature"] = True', "d['_cachet'] = x",
                 'd.update(_signature=True)', 'json = \'{"_cachet": true}\'',
                 'k = "_signature"'):
        assert analyser_action_sensible(code, "python")[0] == \
            "signature ou cachet sur un document", code
    assert analyser_action_sensible("signature = 3", "python")[0] == ""


def test_jamais_la_case_du_client_meme_en_premier():
    case = documents._notre_case
    nous, client = ({"libelle": "Technicien", "lignes": ["Signature :"]},
                    {"libelle": "Client", "lignes": ["Signature :"]})
    assert case([nous, client]) == 0
    assert case([client, nous]) == 1
    assert case([client]) is None
    assert case([{"libelle": "", "lignes": ["Bon pour accord"]}, nous]) == 1
    for info in documents.TYPES.values():
        for bloc in info["blocs"]:
            if bloc["genre"] == "signatures":
                assert case(bloc["champs"]) == 0
