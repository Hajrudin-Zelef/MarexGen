"""Lot 11 : corpus de documents (src/corpus.py)."""

import os
import subprocess
import sys
import threading
import zipfile

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

import corpus  # noqa: E402


def fabriquer_pdf(pages):
    """PDF minimal : une page par texte (None = page sans texte, comme un scan)."""
    objets = []
    def ajouter(contenu):
        objets.append(contenu)
        return len(objets)
    police = ajouter(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    ids_pages = []
    racine_pages = None
    # réserver l'objet Pages après création des pages
    contenus = []
    for texte in pages:
        if texte is None:
            flux = b""
        else:
            lignes = texte.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
            flux = b"BT /F1 11 Tf 50 750 Td 14 TL " + b" ".join(b"(" + l + b") '" for l in lignes.split(b"\n")) + b" ET"
        contenus.append(ajouter(b"<< /Length %d >>\nstream\n" % len(flux) + flux + b"\nendstream"))
    pages_id = len(objets) + len(pages) + 1
    for c in contenus:
        ids_pages.append(ajouter(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] /Contents %d 0 R /Resources << /Font << /F1 %d 0 R >> >> >>" % (pages_id, c, police)))
    kids = b" ".join(b"%d 0 R" % i for i in ids_pages)
    assert ajouter(b"<< /Type /Pages /Kids [" + kids + b"] /Count %d >>" % len(ids_pages)) == pages_id
    catalogue = ajouter(b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id)
    sortie = bytearray(b"%PDF-1.4\n")
    positions = []
    for i, o in enumerate(objets, start=1):
        positions.append(len(sortie))
        sortie += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(sortie)
    sortie += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objets) + 1)
    for pos in positions:
        sortie += b"%010d 00000 n \n" % pos
    sortie += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objets) + 1, catalogue, xref)
    return bytes(sortie)


_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def fabriquer_docx(chemin, corps_xml):
    with zipfile.ZipFile(chemin, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml",
                   f'<?xml version="1.0" encoding="UTF-8"?><w:document {_W}><w:body>'
                   + corps_xml + "</w:body></w:document>")


def p(texte, style=None):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}<w:r><w:t xml:space=\"preserve\">{texte}</w:t></w:r></w:p>"


@pytest.fixture
def docs(tmp_path):
    d = tmp_path / "Mes documents"
    (d / "sous dossier").mkdir(parents=True)
    (d / "notes.md").write_text(
        "# Installation\nLe réseau Wi-Fi du bureau s'appelle MEDIATEC-5G.\n\n"
        "# Dépannage\nRedémarrer le routeur avant d'appeler le support.\n", encoding="utf-8")
    (d / "sous dossier" / "liste.txt").write_bytes("Pièces à commander : toner Canon C3530.".encode("cp1252"))
    (d / "rapport.pdf").write_bytes(fabriquer_pdf(
        ["Rapport Sotaserv\nPointeuses Dahua installées sur 5 sites.", None,
         "Page trois : serveur DSS OneBox à Cocody."]))
    fabriquer_docx(d / "fiche.docx",
                   p("Fiche d'intervention", "Heading1")
                   + p("Copieur Canon : bourrage papier réglé.")
                   + "<w:tbl><w:tr><w:tc>" + p("Client") + "</w:tc><w:tc>" + p("Mediatec Abidjan")
                   + "</w:tc></w:tr></w:tbl>")
    (d / "~$fiche.docx").write_bytes(b"verrou word")
    (d / "image.png").write_bytes(b"\x89PNG")
    (d / ".cache").mkdir()
    (d / ".cache" / "cache.txt").write_text("caché", encoding="utf-8")
    return d


def test_decouper_taille_chevauchement_et_coupes_propres():
    phrases = " ".join(f"Phrase numéro {i} sur le réseau." for i in range(200))
    texte = "Premier paragraphe court.\n\n" + phrases + "\n\n" + "x" * 2000
    morceaux = corpus.decouper(texte)
    assert all(len(m) <= corpus.MORCEAU for m in morceaux)
    assert len(morceaux) > 5
    # Chevauchement : le début d'un morceau reprend la fin du précédent.
    repris = sum(1 for a, b in zip(morceaux, morceaux[1:]) if b[:40] in a)
    assert repris >= len(morceaux) // 2
    # Coupes aux fins de phrase quand c'est possible.
    assert any(m.rstrip().endswith("réseau.") for m in morceaux)
    assert corpus.decouper("") == []
    assert corpus.decouper("court") == ["court"]


def test_lectures_par_format(docs):
    md = corpus.lire_markdown(str(docs / "notes.md"))
    assert [loc["section"] for loc, _ in md] == ["Installation", "Dépannage"]
    blocs, scannees = corpus.lire_pdf(str(docs / "rapport.pdf"))
    assert [loc["page"] for loc, _ in blocs] == [1, 3] and scannees == 1
    docx = corpus.lire_docx(str(docs / "fiche.docx"))
    assert docx[0][0]["section"] == "Fiche d'intervention"
    assert "Client | Mediatec Abidjan" in docx[0][1]
    assert "toner Canon" in corpus.lire_texte(str(docs / "sous dossier" / "liste.txt"))[0][1]


def test_indexer_puis_chercher_cite_fichier_page_section(docs, tmp_path):
    base = str(tmp_path / "corpus.db")
    bilan = corpus.indexer(str(docs), base)
    assert bilan["fichiers"] == 4 and bilan["ajoutes"] == 4 and bilan["erreurs"] == 0
    assert bilan["pages_scannees"] == 1
    assert bilan["fichiers_scannes"] == [{"fichier": "rapport.pdf", "pages": 1}]

    r = corpus.chercher("Où est installé le serveur DSS ?", base=base)
    assert r[0]["fichier"] == "rapport.pdf" and r[0]["page"] == 3
    r = corpus.chercher("nom du reseau wifi", base=base)          # sans accent
    assert r[0]["fichier"] == "notes.md" and r[0]["section"] == "Installation"
    r = corpus.chercher("pièce TONER", base=base)                  # pluriel/casse
    assert r[0]["fichier"] == os.path.join("sous dossier", "liste.txt")
    r = corpus.chercher("bourrage du copieur", base=base)
    assert r[0]["fichier"] == "fiche.docx" and r[0]["section"] == "Fiche d'intervention"
    assert corpus.chercher("le de la", base=base) == []            # que des mots vides
    texte = corpus.formater("serveur", corpus.chercher("serveur", base=base))
    assert "[1] rapport.pdf — page 3" in texte


@pytest.mark.parametrize("piege", [
    '"', 'a"b', "NEAR(réseau serveur)", "réseau*", "(serveur", "serveur)", "- OR AND NOT",
    "^serveur", "fichier:notes", "{texte}", "''", "\x00", "🙂", "a" * 5000,
])
def test_questions_piegees_sans_exception(docs, tmp_path, piege):
    base = str(tmp_path / "corpus.db")
    corpus.indexer(str(docs), base)
    assert isinstance(corpus.chercher(piege, base=base), list)


def test_incremental_ajout_modif_suppression(docs, tmp_path):
    base = str(tmp_path / "corpus.db")
    corpus.indexer(str(docs), base)
    bilan = corpus.indexer(str(docs), base)
    assert (bilan["ajoutes"], bilan["modifies"], bilan["supprimes"]) == (0, 0, 0)

    (docs / "nouveau.txt").write_text("Le groupe électrogène est au sous-sol.", encoding="utf-8")
    notes = docs / "notes.md"
    notes.write_text("# Installation\nLe nouveau réseau s'appelle KOFFI-NET.\n", encoding="utf-8")
    st = os.stat(notes)
    os.utime(notes, (st.st_atime, st.st_mtime + 5))
    os.remove(docs / "sous dossier" / "liste.txt")
    bilan = corpus.indexer(str(docs), base)
    assert (bilan["ajoutes"], bilan["modifies"], bilan["supprimes"]) == (1, 1, 1)
    assert all(r["fichier"] != "notes.md" for r in corpus.chercher("MEDIATEC-5G", base=base))
    assert corpus.chercher("KOFFI-NET", base=base)[0]["fichier"] == "notes.md"
    assert corpus.chercher("toner", base=base) == []
    assert corpus.chercher("groupe électrogène", base=base)[0]["fichier"] == "nouveau.txt"


def test_erreurs_signalees_et_autre_dossier_repart_de_zero(docs, tmp_path):
    (docs / "abime.pdf").write_bytes(b"%PDF-1.4 pas vraiment un pdf")
    (docs / "ancien.docx").write_bytes(b"pas un zip")
    (docs / "vide.txt").write_text("   ", encoding="utf-8")
    base = str(tmp_path / "corpus.db")
    bilan = corpus.indexer(str(docs), base)
    erreurs = {e["fichier"]: e["erreur"] for e in bilan["liste_erreurs"]}
    assert set(erreurs) == {"abime.pdf", "ancien.docx", "vide.txt"}
    assert "abîmé" in erreurs["ancien.docx"]
    assert bilan["fichiers"] == 4                      # les bons restent indexés

    autre = tmp_path / "autre"
    autre.mkdir()
    (autre / "a.txt").write_text("contenu unique zebre", encoding="utf-8")
    bilan = corpus.indexer(str(autre), base)
    assert bilan["fichiers"] == 1 and corpus.chercher("serveur", base=base) == []
    with pytest.raises(ValueError):
        corpus.indexer(str(tmp_path / "absent"), base)


def test_arret_interrompt_sans_supprimer(docs, tmp_path):
    base = str(tmp_path / "corpus.db")
    corpus.indexer(str(docs), base)
    arret = threading.Event()
    arret.set()
    bilan = corpus.indexer(str(docs), base, forcer=True, arret=arret)
    assert bilan["interrompu"] is True and bilan["fichiers"] == 4


def test_statut_sans_base(tmp_path):
    etat = corpus.statut(str(tmp_path / "rien.db"))
    assert etat["fichiers"] == 0 and etat["liste_erreurs"] == []
    assert not (tmp_path / "rien.db").exists()


def test_cli_chercher_utf8(docs, tmp_path):
    base = str(tmp_path / "corpus.db")
    corpus.indexer(str(docs), base)
    script = os.path.join(RACINE, "src", "corpus.py")
    sortie = subprocess.run([sys.executable, script, "chercher", "serveur DSS", "--base", base],
                            capture_output=True, timeout=60)
    assert sortie.returncode == 0
    texte = sortie.stdout.decode("utf-8")
    assert "rapport.pdf — page 3" in texte and "Cocody" in texte
    vide = subprocess.run([sys.executable, script, "chercher", "x", "--base", str(tmp_path / "non.db")],
                          capture_output=True, timeout=60)
    assert vide.returncode == 0 and "pas encore indexé" in vide.stdout.decode("utf-8")
