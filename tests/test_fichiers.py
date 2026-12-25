"""Lot 14j-2 : outil src/fichiers.py (lire / creer) et src/pdf.py."""

import concurrent.futures
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import fichiers  # noqa: E402


def executer(args, stdin=b"", env=None, timeout=40):
    e = dict(os.environ)
    e["PYTHONIOENCODING"] = "utf-8"
    if env:
        e.update(env)
    return subprocess.run(
        [sys.executable, str(RACINE / "src" / "fichiers.py"), *args],
        input=stdin, capture_output=True, timeout=timeout, env=e)


def test_lecture_par_morceaux_sans_trou_ni_doublon(tmp_path):
    contenu = "\n".join(f"Ligne {i:05d} — contenu unique {i * 7}" for i in range(1400))
    f = tmp_path / "long.txt"
    f.write_text(contenu, encoding="utf-8")
    morceaux, debut = [], 0
    for _ in range(60):
        r = executer(["lire", str(f), "--debut", str(debut)])
        assert r.returncode == 0
        sortie = r.stdout.decode("utf-8")
        assert len(sortie) <= 5500
        m = re.search(r"\nSuite : --debut (\d+) \(sur \d+\)$", sortie)
        if m:
            morceaux.append(sortie[:m.start()])
            debut = int(m.group(1))
        else:
            morceaux.append(sortie)
            break
    assert len(morceaux) > 1
    assert "".join(morceaux) == contenu
    assert debut == sum(len(x) for x in morceaux[:-1])


def test_encodages_texte_et_retours_a_la_ligne(tmp_path):
    cas = {
        "utf8.txt": "café\r\nligne 2\n".encode("utf-8"),
        "utf8bom.txt": b"\xef\xbb\xbf" + "café €".encode("utf-8"),
        "utf16le.txt": b"\xff\xfe" + "café œ".encode("utf-16-le"),
        "utf16be.txt": b"\xfe\xff" + "café œ".encode("utf-16-be"),
        "cp1252.txt": "café € œ".encode("cp1252"),
    }
    attendus = {
        "utf8.txt": "café\r\nligne 2\n",
        "utf8bom.txt": "café €",
        "utf16le.txt": "café œ",
        "utf16be.txt": "café œ",
        "cp1252.txt": "café € œ",
    }
    for nom, octets in cas.items():
        p = tmp_path / nom
        p.write_bytes(octets)
        assert fichiers.lire_fichier(str(p)) == attendus[nom], nom


def test_refus_reseau_avant_tout_acces_disque(tmp_path, monkeypatch):
    def interdit(*a, **k):
        raise AssertionError("accès disque interdit avant refus réseau")
    for nom in ("stat", "lstat", "open", "listdir", "scandir"):
        monkeypatch.setattr(os, nom, interdit)
    monkeypatch.setattr(os.path, "lexists", interdit)
    monkeypatch.setattr(os.path, "exists", interdit)
    monkeypatch.setattr(os.path, "isdir", interdit)
    for chemin in (r"\\serveur\partage\fichier.txt", "//serveur/partage/fichier.txt",
                   r"\\?\C:\temp\x.txt", r"\\.\NUL", r"C:\temp\fichier.txt:flux"):
        with pytest.raises(fichiers.Erreur):
            fichiers.lire_fichier(chemin)
        with pytest.raises(fichiers.Erreur):
            fichiers._valider_dossier(chemin)


def test_refus_dossier_protege_binaire(tmp_path):
    dossier = tmp_path / "d"
    dossier.mkdir()
    with pytest.raises(fichiers.Erreur) as e:
        fichiers.lire_fichier(str(dossier))
    assert "dossier" in str(e.value).lower()
    for nom in (".env", ".env.local", "cle.key", "cert.pem", "secrets/nws.cle", "coffre.enc"):
        p = tmp_path / nom
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("secret", encoding="utf-8")
        with pytest.raises(fichiers.Erreur, match="protégé"):
            fichiers.lire_fichier(str(p))
    facture = tmp_path / "facture.envoi.pdf"
    facture.write_bytes(b"%PDF-1.4\n%%EOF\n")
    # pas « protégé » : c'est le PDF qui décidera (ici illisible -> Erreur PDF)
    with pytest.raises(fichiers.Erreur) as ef:
        fichiers.lire_fichier(str(facture))
    assert "protégé" not in str(ef.value)
    binaire = tmp_path / "inconnu.dat"
    binaire.write_bytes(b"\x00\x01\x02\x03" * 20)
    with pytest.raises(fichiers.Erreur, match="binaire"):
        fichiers.lire_fichier(str(binaire))
    # même liste de noms que win/fichiers
    for nom, attendu in [("facture.envoi.pdf", False), (".env", True), (".env.local", True),
                         ("a.key", True), ("a.pem", True), ("printenv", False),
                         ("secrets/x", True), ("coffre.enc", True), ("coffre.enc. ", True)]:
        assert fichiers.est_protege(nom) is attendu, nom


def test_pdf_texte_scanne_et_protege(tmp_path):
    from tests.test_corpus import fabriquer_pdf
    p = tmp_path / "rapport.pdf"
    p.write_bytes(fabriquer_pdf(["Rapport été 2026", None, "Page trois : tableau"]))
    texte = fichiers.lire_fichier(str(p))
    assert "page 1 :" in texte and "Rapport été 2026" in texte
    assert "page 2 : scannée, sans texte" in texte
    assert "page 3 :" in texte and "Page trois" in texte
    # entièrement scanné
    scan = tmp_path / "scan.pdf"
    scan.write_bytes(fabriquer_pdf([None, None]))
    txt = fichiers.lire_fichier(str(scan))
    assert "page 1 : scannée, sans texte" in txt
    assert "PDF entièrement scanné" in txt
    # chiffré
    import pypdf
    chiffre = tmp_path / "chiffre.pdf"
    w = pypdf.PdfWriter()
    w.add_blank_page(width=200, height=200)
    w.encrypt("secret")
    with open(chiffre, "wb") as f:
        w.write(f)
    with pytest.raises(fichiers.Erreur, match="mot de passe"):
        fichiers.lire_fichier(str(chiffre))


def test_creation_json_nom_doublon_nom_interdit_et_simultane(tmp_path):
    r = executer(["creer", "rapport.txt", "--dossier", str(tmp_path)], b"bonjour")
    assert r.returncode == 0
    donnees = json.loads(r.stdout.decode("utf-8").strip())
    assert donnees["chemin"] == str(tmp_path / "rapport.txt") and donnees["taille"] == 7
    assert (tmp_path / "rapport.txt").read_text(encoding="utf-8") == "bonjour"
    # jamais d'écrasement
    r2 = executer(["creer", "rapport.txt", "--dossier", str(tmp_path)], b"deux")
    assert json.loads(r2.stdout)["chemin"] == str(tmp_path / "rapport (2).txt")
    r3 = executer(["creer", "rapport.txt", "--dossier", str(tmp_path)], b"trois")
    assert json.loads(r3.stdout)["chemin"] == str(tmp_path / "rapport (3).txt")
    assert (tmp_path / "rapport.txt").read_text(encoding="utf-8") == "bonjour"
    # accents/espaces et points finaux nettoyés
    assert fichiers.valider_nom("  compte été.txt . . ") == "compte été.txt"
    for nom in ("../x.txt", "a/b.txt", r"a\b.txt", "CON.txt", "NUL", "x:flux.txt",
                ".env", ".env.local", "x.exe"):
        with pytest.raises(fichiers.Erreur, match="."):
            fichiers.valider_nom(nom)
    # création simultanée : deux fichiers distincts
    def creer(i):
        return fichiers.creer_fichier("course.txt", f"contenu {i}", str(tmp_path))
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        res = list(ex.map(creer, (1, 2)))
    chemins = {r[0] for r in res}
    assert len(chemins) == 2
    assert all(os.path.isfile(c) for c in chemins)


def test_creation_dossier_defaut_csv_et_echec_sans_reste(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "donnees"))
    r = executer(["creer", "notes.md"], b"# Titre\n\n~~~python\nprint(1)\n~~~")
    assert r.returncode == 0
    chemin = json.loads(r.stdout)["chemin"]
    assert chemin == str(tmp_path / "donnees" / "fichiers" / "notes.md")
    assert "~~~python" in Path(chemin).read_text(encoding="utf-8")
    # CSV : BOM UTF-8 + séparateur ;
    r = executer(["creer", "tableau.csv", "--dossier", str(tmp_path)], b"nom,prix\nA,2\n")
    chemin_csv = json.loads(r.stdout)["chemin"]
    octets = Path(chemin_csv).read_bytes()
    assert octets.startswith(b"\xef\xbb\xbf")
    assert "nom;prix" in octets.decode("utf-8-sig") and "A;2" in octets.decode("utf-8-sig")
    # code .js/.ps1 permis (rien ne les lance)
    for nom in ("outil.js", "script.ps1"):
        c, _, _ = fichiers.creer_fichier(nom, "console.log(1)", str(tmp_path))
        assert os.path.isfile(c)
    # échec de publication : aucun temporaire ni fichier final
    def boom(tmp, dossier, nom):
        raise OSError("disque plein")
    monkeypatch.setattr(fichiers, "_publier_sans_ecraser", boom)
    with pytest.raises(OSError):
        fichiers.creer_fichier("echec.txt", "x", str(tmp_path))
    restes = [p.name for p in tmp_path.iterdir() if p.name.startswith(".marexgen-")]
    assert restes == []
    assert not (tmp_path / "echec.txt").exists()


DOC = "# Rapport été\n\n![schéma](http://x.invalid/a.png)\n\n<b>brut</b>\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n~~~python\nprint('été')\n~~~\n"


def test_morceau_sous_la_limite_du_modele():
    """Au-delà de MAX_SORTIE_MODELE, SAM ne verrait que la fin du morceau."""
    source = (RACINE / "agent_chat.py").read_text(encoding="utf-8")
    limite = int(re.search(r"^MAX_SORTIE_MODELE = (\d+)", source, re.M).group(1))
    assert fichiers.MORCEAU < limite


def test_fichier_vide_fin_et_trop_grand(tmp_path, monkeypatch):
    f = tmp_path / "vide.txt"
    f.write_bytes(b"")
    assert executer(["lire", str(f)]).stdout.decode() == "(fichier vide)"
    f.write_bytes(b"abc")
    assert executer(["lire", str(f), "--debut", "9"]).stdout.decode() == "(fin du fichier)"
    monkeypatch.setattr(fichiers, "TAILLE_MAX", 2)
    with pytest.raises(fichiers.Erreur, match="trop grand"):
        fichiers.lire_fichier(str(f))


def test_retours_windows_non_doubles(tmp_path):
    f = tmp_path / "crlf.txt"
    f.write_bytes(b"a\r\nb\r\n")
    assert executer(["lire", str(f)]).stdout == b"a\r\nb\r\n"


def test_lecteur_reseau_a_lettre_accepte(monkeypatch):
    import ntpath
    monkeypatch.setattr(fichiers.os.path, "splitdrive", ntpath.splitdrive)
    monkeypatch.setattr(fichiers.os.path, "realpath",
                        lambda c: "\\\\srv\\part" + c[2:] if c[0] in "ZC" and "lien" in c or c[0] == "Z" else c)
    assert fichiers._reel(r"Z:\doc\a.txt") == r"Z:\doc\a.txt"
    assert fichiers._reel(r"C:\lien\a.txt").startswith("\\\\")   # lien vers le réseau : refusé ensuite


def test_pdf_repli_md_si_pdf_impossible(tmp_path, monkeypatch):
    # Playwright absent, quelle que soit la machine.
    faux = tmp_path / "faux"
    faux.mkdir()
    (faux / "playwright.py").write_text("raise ImportError('absent')", encoding="utf-8")
    dossier = tmp_path / "sortie"
    r = executer(["creer", "rapport.pdf", "--dossier", str(dossier)], DOC.encode("utf-8"),
                 env={"PYTHONPATH": str(faux)})
    assert r.returncode == 0
    d = json.loads(r.stdout.decode("utf-8"))
    assert d["chemin"].endswith("rapport.md")
    assert d["note"].startswith("PDF impossible :")
    assert "~~~python" in Path(d["chemin"]).read_text(encoding="utf-8")
    assert [p.name for p in dossier.iterdir()] == ["rapport.md"]


def test_pdf_html_sans_html_brut_ni_image():
    pytest.importorskip("markdown_it")
    import pdf
    page = pdf.markdown_vers_html(DOC)
    assert "schéma" in page and "x.invalid" not in page and "<img" not in page
    assert "&lt;b&gt;" in page and "<table>" in page and '<code class="language-python">' in page
    assert "default-src 'none'" in page


def test_pdf_appels_playwright_valides(tmp_path, monkeypatch):
    """Sans Chromium : chaque appel est comparé à la vraie signature Playwright
    (page.pdf n'a pas de « timeout » : l'appel échouait toujours)."""
    api = pytest.importorskip("playwright.sync_api")
    pytest.importorskip("markdown_it")
    import inspect
    import pdf
    appels = []

    class Faux:
        def __init__(self, genre):
            self.genre = genre
            if genre is api.Playwright:
                self.chromium = Faux(api.BrowserType)

        def __getattr__(self, nom):
            signature = inspect.signature(getattr(self.genre, nom))

            def appel(*a, **k):
                signature.bind(self, *a, **k)
                appels.append(nom)
                if nom == "pdf":
                    Path(k["path"]).write_bytes(b"%PDF")
                return {"launch": Faux(api.Browser), "new_context": Faux(api.BrowserContext),
                        "new_page": Faux(api.Page)}.get(nom)
            return appel

    class Gestionnaire:
        def __enter__(self):
            return Faux(api.Playwright)

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(api, "sync_playwright", Gestionnaire)
    pdf.generer_pdf(DOC, str(tmp_path / "a.pdf"))
    assert {"launch", "route", "set_content", "pdf", "close"} <= set(appels)


def test_pdf_delai_depasse_coupe_le_processus(tmp_path):
    code = ("import sys, time, io; sys.path.insert(0, %r); import pdf; pdf.DELAI_TOTAL = 0.3\n"
            "pdf.generer_pdf = lambda *a: time.sleep(20)\n"
            "sys.exit(pdf.main([%r]))" % (str(RACINE / "src"), str(tmp_path / "x.pdf")))
    r = subprocess.run([sys.executable, "-c", code], input=b"# x", capture_output=True, timeout=10,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    assert r.returncode == 1 and "délai dépassé" in r.stdout.decode("utf-8")


def _chromium_present():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch(headless=True).close()
        return True
    except Exception:
        return False


def test_pdf_reel_si_chromium_present(tmp_path):
    pytest.importorskip("markdown_it")
    if not _chromium_present():
        pytest.skip("Chromium absent")
    r = executer(["creer", "rapport.pdf", "--dossier", str(tmp_path)], DOC.encode("utf-8"))
    d = json.loads(r.stdout.decode("utf-8"))
    assert d["chemin"].endswith(".pdf"), d
    import pypdf
    texte = "\n".join((p.extract_text() or "") for p in pypdf.PdfReader(d["chemin"]).pages)
    assert "Rapport été" in texte and "schéma" in texte


def test_extraire_chemins_cartes_reparation_et_limite():
    texte = (':::carte {"type":"fichier","chemin":"C:\\Users\\SAV\\rapport.pdf"} :::\n'
             ':::carte {"type":"fichier","chemin":"C:\\\\temp\\\\a.csv"} :::\n'
             ':::carte {"type":"fiche","titre":"x"} :::')
    assert fichiers.extraire_chemins_cartes(texte) == [
        r"C:\Users\SAV\rapport.pdf", r"C:\temp\a.csv"]
    beaucoup = "\n".join(f':::carte {{"type":"fichier","chemin":"C:\\\\t\\\\f{i}.txt"}} :::'
                         for i in range(14))
    assert len(fichiers.extraire_chemins_cartes(beaucoup)) == 10
    # Lot 14k : le champ lire:true ne change rien à l'extraction des chemins.
    avec_lire = ':::carte {"type":"fichier","chemin":"C:\\\\temp\\\\film.mp4","lire":true} :::'
    assert fichiers.extraire_chemins_cartes(avec_lire) == [r"C:\temp\film.mp4"]


def test_l14l_carte_voix_acceptee_champs_inconnus_ignores():
    from fichiers import _RE_CARTE
    assert fichiers.contient_carte_voix(':::carte {"type":"voix"} :::')
    assert fichiers.contient_carte_voix(
        'Texte.\n:::carte {"type":"voix","inconnu":1,"extra":{"a":[1,2]}} :::\nFin.')
    assert fichiers.contient_carte_voix(":::carte {\"type\": \"voix\"} :::")
    assert not fichiers.contient_carte_voix("pas de carte")
    assert not fichiers.contient_carte_voix(':::carte {"type":"fiche","titre":"x"} :::')
    assert not fichiers.contient_carte_voix(':::carte {"type":"fichier","chemin":"C:\\\\a.txt"} :::')
    # L'extraction des cartes fichier reste intacte avec une carte voix.
    assert fichiers.extraire_chemins_cartes(
        ':::carte {"type":"voix"} :::\n:::carte {"type":"fichier","chemin":"C:\\\\a.txt"} :::'
    ) == [r"C:\a.txt"]
