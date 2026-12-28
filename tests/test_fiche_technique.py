"""Lot 18-6 : fiche technique universelle (11e type de document).

Blocs sans donnée absents, titres numérotés par le code, produits en
grande taille ou en ligne, photos locales vérifiées par leurs octets,
aucun prix. Le PDF réel est sauté sans Chromium (comme les autres
tests documents) : le HTML qui le nourrit est toujours testé.
"""

import binascii
import copy
import json
import re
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


@pytest.fixture()
def donnees(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "data"))
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    documents.assurer_dossiers(2027)
    return tmp_path


def texte_docx(chemin):
    with zipfile.ZipFile(chemin) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    racine = ET.fromstring(xml)
    return "\n".join(t.text or "" for t in racine.iter(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")), xml


def base(**kw):
    d = {"titre": "Fiche test", "client": {"nom": "Client Test"},
         "date": "2027-01-05"}
    d.update(kw)
    return d


def html(d):
    return documents.apercu_donnees("fiche_technique", d)["html"]


def png_octets(largeur=400, hauteur=200):
    def morceau(genre, contenu):
        return (struct.pack(">I", len(contenu)) + genre + contenu
                + struct.pack(">I", binascii.crc32(genre + contenu)
                              & 0xFFFFFFFF))
    ihdr = struct.pack(">IIBBBBB", largeur, hauteur, 8, 2, 0, 0, 0)
    brut = b"".join(b"\x00" + b"\x80\x80\x80" * largeur
                    for _ in range(hauteur))
    return (b"\x89PNG\r\n\x1a\n" + morceau(b"IHDR", ihdr)
            + morceau(b"IDAT", zlib.compress(brut)) + morceau(b"IEND", b""))


def jpeg_octets(largeur=300, hauteur=100):
    app0 = b"\xff\xe0" + struct.pack(">H", 16) \
        + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = b"\xff\xc0" + struct.pack(">H", 17) + b"\x08" \
        + struct.pack(">HH", hauteur, largeur) \
        + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    sos = b"\xff\xda" + struct.pack(">H", 12) \
        + b"\x03\x01\x00\x02\x11\x03\x11\x00\x3f\x00"
    return b"\xff\xd8" + app0 + sof + sos + b"\x00\xff\xd9"


# 1. Un seul produit : pas de composition, pas d'options, pas de numéros.
def test_un_seul_produit(donnees):
    d = base(produits=[{"nom": "Copieur Test", "reference": "EX-1",
                        "quantite": 1,
                        "caracteristiques": [
                            {"libelle": "Vitesse", "valeur": "25 ppm"}]}])
    page = html(d)
    assert "Produits" in page and "Copieur Test" in page
    assert "Composition" not in page and "Options" not in page
    assert "1. Produits" not in page
    r = documents.creer_document("fiche_technique", d)
    texte, _ = texte_docx(r["chemin_word"])
    assert "Composition" not in texte and "Options" not in texte
    assert "Vitesse" in texte and "25 ppm" in texte


# 2. Projet complet : ordre des blocs et numérotation sans trou.
def test_projet_complet_ordre_et_numerotation(donnees):
    page = html(copy.deepcopy(documents.TYPES["fiche_technique"]["exemple"]))
    titres = ["1. Contexte et objectifs", "2. Architecture",
              "3. Composition", "4. Produits", "5. Performances",
              "6. Options", "7. Accessoires",
              "8. Installation (exemple)", "9. Garantie et validité",
              "Sources : "]
    positions = [page.index(t) for t in titres]
    assert positions == sorted(positions)
    assert "Secteur → Onduleur → Postes et réseau" in page
    assert "Option A" in page and "Option B" in page
    assert "Les options en bref" in page and "Comment choisir" in page
    assert "Bon pour accord" in page
    # Un bloc retiré ne laisse pas de trou dans les numéros.
    d = copy.deepcopy(documents.TYPES["fiche_technique"]["exemple"])
    del d["architecture"], d["accessoires"]
    page = html(d)
    numeros = re.findall(r"<h2[^>]*>(\d+)\. ", page)
    assert numeros == [str(i) for i in range(1, len(numeros) + 1)]
    assert len(numeros) == 7


# 3. Bloc vide : son titre n'est ni dans le HTML ni dans le Word.
def test_bloc_vide_absent(donnees):
    d = base(contexte="Contexte test", performances=[],
             accessoires=[], sections=[{"titre": "", "texte": ""}])
    page = html(d)
    for absent in ("Performances", "Accessoires", "Composition",
                   "Produits", "Options", "IMAGE", "Sources"):
        assert absent not in page
    r = documents.creer_document("fiche_technique", d)
    texte, _ = texte_docx(r["chemin_word"])
    for absent in ("Performances", "Accessoires", "Composition",
                   "Produits", "Options", "IMAGE"):
        assert absent not in texte


# 4. Taille automatique des produits, colonne Photo absente sans photo.
def test_taille_automatique_et_colonne_photo(donnees):
    produits = [
        {"nom": "Grand Test", "caracteristiques": [
            {"libelle": f"C{i}", "valeur": "v"} for i in range(4)]},
        {"nom": "Ligne Un", "quantite": 2, "essentiel": "Essentiel un"},
        {"nom": "Ligne Deux", "quantite": "3 boîtes de 305 m",
         "essentiel": "Essentiel deux"},
    ]
    page = html(base(produits=produits))
    assert "Grand Test" in page and "essentiel" in page
    assert page.count("&#x27;essentiel") == 1      # un seul tableau de lignes
    assert ">Photo<" not in page               # aucune photo, pas de colonne
    assert "3 boîtes de 305 m" in page          # quantité en texte
    # Taille forcée en ligne, même pour un seul produit.
    page = html(base(produits=[{"nom": "Seul en ligne", "taille": "ligne",
                                "essentiel": "Essentiel"}]))
    assert "essentiel" in page and "Seul en ligne" in page


# 5. Photo : JPEG et PNG acceptés, faux JPEG et http refusés,
# proportions gardées, photo copiée (refait sans l'original).
def test_photos(donnees):
    photo_png = donnees / "produit.png"
    photo_png.write_bytes(png_octets(400, 200))
    photo_jpg = donnees / "produit.jpg"
    photo_jpg.write_bytes(jpeg_octets(300, 100))
    faux = donnees / "faux.jpg"
    faux.write_bytes(b"ceci n'est pas un jpeg")
    d = base(produits=[{
        "nom": "Produit Photo", "quantite": 1, "photos": [
            {"fichier": str(photo_png), "legende": "Vue de face"},
            {"fichier": str(photo_jpg), "legende": "Vue de dos"},
            {"fichier": str(faux), "legende": "Fausse"},
        ]}])
    r = documents.creer_document("fiche_technique", d)
    assert any("photo refusée" in a for a in r["avertissements"])
    page = html(base(produits=[{
        "nom": "Produit Photo", "photos": [
            {"fichier": str(photo_png), "legende": "Vue de face"}]}]))
    assert 'alt="Vue de face"' in page
    ratios = [float(a) / float(b) for a, b in
              re.findall(r'width:([\d.]+)mm;height:([\d.]+)mm', page)]
    assert any(abs(ratio - 2.0) < 0.01 for ratio in ratios)
    # Adresse http refusée avec une phrase claire, sans téléchargement.
    apercu = documents.apercu_donnees("fiche_technique", base(produits=[{
        "nom": "Produit Web", "photos": [
            {"fichier": "https://exemple.invalid/photo.jpg"}]}]))
    messages = [a["message"] for a in
                apercu["avertissements_detail"]]
    assert any("adresses http ne sont pas acceptées" in m for m in messages)
    assert "exemple.invalid" not in apercu["html"]
    # Copie dans les données : l'original supprimé, on refait quand même.
    stocke = json.loads(Path(r["chemin_json"]).read_text(encoding="utf-8"))
    fichiers = [p["fichier"] for p in
                stocke["donnees"]["produits"][0]["photos"]]
    assert fichiers[0].startswith("photos/") and fichiers[1].startswith(
        "photos/")
    copie = donnees / "data" / "documents" / fichiers[0]
    assert copie.is_file()
    photo_png.unlink()
    photo_jpg.unlink()
    r2 = documents.creer_document(
        "fiche_technique", {"_base": r["chemin_json"]})
    with zipfile.ZipFile(r2["chemin_word"]) as z:
        medias = [n for n in z.namelist() if n.startswith("word/media/")]
    assert len(medias) == 2


def test_photos_limites_et_signature_reservee(donnees):
    trop = donnees / "trop.png"
    trop.write_bytes(png_octets(10, 10) + b"\x00" * (3 * 1024 * 1024))
    apercu = documents.apercu_donnees("fiche_technique", base(produits=[{
        "nom": "Produit", "photos": [{"fichier": str(trop)}]}]))
    assert any("3 Mo" in a["message"]
               for a in apercu["avertissements_detail"])
    with pytest.raises(documents.Erreur, match="40 au plus"):
        documents.creer_document("fiche_technique", base(produits=[{
            "nom": "Produit",
            "photos": [{"fichier": f"/tmp/p{i}.png"} for i in range(41)]}]))
    # La signature stockée ne peut jamais devenir une photo de fiche.
    reserve = donnees / "data" / "documents" / "signature-cachet"
    reserve.mkdir(parents=True, exist_ok=True)
    (reserve / "signature.png").write_bytes(png_octets(100, 50))
    apercu = documents.apercu_donnees("fiche_technique", base(produits=[{
        "nom": "Produit",
        "photos": [{"fichier": str(reserve / "signature.png")}]}]))
    assert any("réservé" in a["message"]
               for a in apercu["avertissements_detail"])
    assert "data:image" not in apercu["html"].split("Produit")[1]


# 6. Comparaison avec un mauvais nombre de valeurs : erreur claire.
def test_comparaison_mauvais_nombre_de_valeurs(donnees):
    d = base(options=[{"titre": "A"}, {"titre": "B"}],
             comparaison=[{"critere": "Autonomie",
                           "valeurs": ["12 minutes"]}])
    with pytest.raises(documents.Erreur, match="une par option"):
        documents.creer_document("fiche_technique", d)
    apercu = documents.apercu_donnees("fiche_technique", d)
    assert any("une par option" in e["message"]
               for e in apercu["erreurs"])


# 7. Texte avec <, & et guillemets : échappé dans le HTML et le Word.
def test_echappement(donnees):
    d = base(titre='Fiche <test> & "guillemets"',
             produits=[{"nom": 'Produit <b> & "x"',
                        "description": "5 < 6 & 7 > 2"}])
    page = html(d)
    assert "<test>" not in page and "&lt;test&gt;" in page
    assert "<b> &" not in page
    r = documents.creer_document("fiche_technique", d)
    texte, xml = texte_docx(r["chemin_word"])
    assert 'Produit <b> & "x"' in texte
    assert "<b> &" not in xml and "&lt;b&gt;" in xml


# 8. Le Word s'ouvre comme un zip valide, images et relations comprises.
def test_word_zip_images_relations(donnees):
    photo_png = donnees / "a.png"
    photo_png.write_bytes(png_octets(400, 200))
    photo_jpg = donnees / "b.jpg"
    photo_jpg.write_bytes(jpeg_octets(300, 100))
    d = base(produits=[{"nom": "Produit Photo", "photos": [
        {"fichier": str(photo_png), "legende": "Légende test"},
        {"fichier": str(photo_jpg)}]}],
        accessoires=[{"nom": "Accessoire Test", "quantite": 1,
                      "usage": "Usage test",
                      "photo": {"fichier": str(photo_png)}}])
    r = documents.creer_document("fiche_technique", d)
    with zipfile.ZipFile(r["chemin_word"]) as z:
        assert z.testzip() is None
        noms = z.namelist()
        xml = z.read("word/document.xml").decode("utf-8")
        rels = z.read("word/_rels/document.xml.rels").decode("utf-8")
        types = z.read("[Content_Types].xml").decode("utf-8")
    medias = [n for n in noms if n.startswith("word/media/")]
    assert len(medias) == 2          # la même photo n'est copiée qu'une fois
    for media in medias:
        assert media.removeprefix("word/") in rels
    assert 'Extension="png"' in types and 'Extension="jpg"' in types
    assert 'descr="Légende test"' in xml
    assert 'descr="Produit Photo"' in xml     # alt = nom sans légende
    extents = re.findall(r'<wp:extent cx="(\d+)" cy="(\d+)"/>', xml)
    ratios = [int(cx) / int(cy) for cx, cy in extents]
    assert any(abs(ratio - 2.0) < 0.01 for ratio in ratios)
    assert any(abs(ratio - 3.0) < 0.01 for ratio in ratios)


# 9. Aucun mot de prix ajouté par le code.
def test_aucun_prix(donnees):
    d = copy.deepcopy(documents.TYPES["fiche_technique"]["exemple"])
    d["produits"][0]["prix_unitaire"] = 123456
    d["composition"][0]["prix"] = 123456
    page = html(d)
    for absent in ("Prix", "prix", "F CFA", "Total", "123456", "123 456"):
        assert absent not in page
    r = documents.creer_document("fiche_technique", d)
    texte, _ = texte_docx(r["chemin_word"])
    for absent in ("Prix", "prix", "F CFA", "Total"):
        assert absent not in texte
    champs = documents.TYPES["fiche_technique"]["champs"]
    assert not any("prix" in c["cle"] or "prix" in c["libelle"].lower()
                   for c in champs)


def test_regles_diverses(donnees):
    info = documents.TYPES["fiche_technique"]
    assert info["dossier"] == "fiches-techniques"
    assert info["une_page"] is False
    assert "numerotation" not in info
    # Valeur vide : « à confirmer », le code n'invente rien.
    page = html(base(produits=[{"nom": "Produit", "caracteristiques": [
        {"libelle": "Puissance", "valeur": ""}]}]))
    assert "à confirmer" in page
    # Sources des produits jointes sans doublon.
    page = html(base(
        sources=["Source commune"],
        produits=[{"nom": "Produit", "source": "Source commune"},
                  {"nom": "Autre", "source": "Source autre",
                   "taille": "ligne", "essentiel": "x"}]))
    assert page.count("Source commune") == 1
    assert "Source autre" in page
    # Exemple fictif : un produit en grande taille, deux en ligne,
    # une option A / B.
    reglages, _ = documents.lire_reglages()
    ctx = {"reglages": reglages, "vierge": False, "exemple": True}
    prepare = info["preparer"](copy.deepcopy(info["exemple"]), ctx)
    assert [p["taille"] for p in prepare["fiche"]["produits"]] == [
        "grande", "ligne", "ligne"]
    assert len(prepare["fiche"]["options"]) == 2
    assert "(exemple)" in info["exemple"]["client"]["nom"] \
        or "Exemple" in info["exemple"]["client"]["nom"]
    # Vierge : ni exemple, ni titre de bloc vide.
    r = documents.creer_document("fiche_technique", vierge=True,
                                 avec_json=False)
    texte, _ = texte_docx(r["chemin_word"])
    assert "exemple" not in texte.lower()
    assert "Composition" not in texte and "Produits" not in texte
    # Formulaire du volet : champs simples et tableaux de saisie.
    schema = documents.formulaire_document("fiche_technique")
    cles = [c["cle"] for c in schema["champs"]]
    assert "titre" in cles and "architecture.flux" in cles
    assert [t["cle"] for t in schema["tableaux"]] == [
        "departs", "composition", "performances"]


def jpeg_couche(sens, largeur=400, hauteur=200):
    """JPEG minimal avec une orientation de téléphone (EXIF 0x0112)."""
    tiff = b"MM\0*" + struct.pack(">IH", 8, 1) \
        + struct.pack(">HHIHH", 0x0112, 3, 1, sens, 0) + b"\0" * 4
    exif = b"Exif\0\0" + tiff
    sof = struct.pack(">BHHB", 8, hauteur, largeur, 1) + b"\x01\x11\0"
    return (b"\xff\xd8\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif
            + b"\xff\xc0" + struct.pack(">H", len(sof) + 2) + sof + b"\xff\xd9")


def test_photo_de_telephone_redressee(donnees):
    photo = donnees / "tel.jpg"
    photo.write_bytes(jpeg_couche(6))
    d = base(produits=[{"nom": "Copieur", "photos": [
        {"fichier": str(photo)}, {"fichier": str(photo)}]}])
    m = re.search(r'photo-fiche"><img[^>]*width:([\d.]+)mm;height:([\d.]+)mm', html(d))
    assert float(m[1]) < float(m[2])  # debout, comme prise
    fiche = documents.creer_document("fiche_technique", d)
    chemin = next(Path(p) for p in json.dumps(fiche).replace("\\\\", "\\").split('"')
                  if p.endswith(".docx") and Path(p).is_file())
    _t, xml = texte_docx(chemin)
    assert 'rot="5400000"' in xml
    ids = re.findall(r'<wp:docPr id="(\d+)"', xml)
    assert len(ids) == 2 == len(set(ids))
    with zipfile.ZipFile(chemin) as z:  # pas redressée deux fois
        image = next(n for n in z.namelist() if n.endswith(".jpg"))
        assert documents._rotation_exif(z.read(image))[0] == 0
