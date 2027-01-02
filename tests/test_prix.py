"""Lot 18-9 : prix fournisseurs — aucun appel réseau, pages d'exemple
(exemple.test seulement, aucun vrai fournisseur)."""
import datetime
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import documents  # noqa: E402
import prix  # noqa: E402


@pytest.fixture()
def donnees(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "data"))
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    monkeypatch.delenv("MAREXGEN_CLE_APPLI", raising=False)
    documents.assurer_dossiers(2027)
    return tmp_path / "data"


@pytest.fixture()
def appli(donnees, monkeypatch):
    """Preuve de l'appli (même mécanisme que signature-cachet)."""
    cle = "cle-de-test"
    dossier = donnees / "documents" / "signature-cachet"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "appli.sha256").write_text(
        hashlib.sha256(cle.encode()).hexdigest(), encoding="ascii")
    monkeypatch.setenv("MAREXGEN_CLE_APPLI", cle)
    return donnees


def ecrire_sites(sites=None, reglages=None):
    prix._assurer()
    Path(prix._chemin("fournisseurs.json")).write_text(json.dumps({
        "version": 1,
        "sites": sites if sites is not None else [{
            "id": "s1", "nom": "Fournisseur Exemple",
            "adresse": "https://exemple.test",
            "recherche": "https://exemple.test/recherche?q={mots}",
            "prix": "ht", "devise": "EUR", "pays": "Exemple"}],
        "reglages": reglages or dict(prix.REGLAGES_DEFAUT)}),
        encoding="utf-8")


PAGE_JSONLD = """<html><head><title>Switch exemple</title>
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"Product",
 "name":"Switch 24 ports PoE exemple","brand":{"name":"MarqueExemple"},
 "sku":"SW-24-EX",
 "offers":{"@type":"Offer","price":"1250.50","priceCurrency":"EUR",
           "availability":"https://schema.org/InStock",
           "url":"https://exemple.test/produit/sw-24"}}
</script></head><body><h1>Switch</h1></body></html>"""

PAGE_GRAPH = """<html><head>
<script type="application/ld+json">
{"@graph":[{"@type":"WebPage","name":"Page"},
 {"@type":"Product","name":"Onduleur exemple","mpn":"OND-1",
  "offers":{"@type":"AggregateOffer","lowPrice":300,
            "highPrice":450,"priceCurrency":"EUR"}}]}
</script></head><body></body></html>"""

PAGE_CASSEE = """<html><head>
<script type="application/ld+json">{pas du json</script>
<meta property="product:price:amount" content="385.000">
<meta property="product:price:currency" content="XOF">
<meta property="og:title" content="Copieur exemple">
</head><body></body></html>"""

PAGE_MICRO = """<html><body><div itemscope>
<h1 itemprop="name">Imprimante exemple</h1>
<span itemprop="sku">IMP-9</span>
<span itemprop="price" content="1 250,50">1 250,50 €</span>
<meta itemprop="priceCurrency" content="EUR">
</div></body></html>"""

PAGE_CARTE = """<html><body><ul>
<li class="product"><a href="/produits/switch-exemple.html">
<h2>Switch exemple carte</h2></a>
<span class="price">385 000 F CFA</span><span>En stock</span></li>
</ul></body></html>"""


# ── 1-2. extraction et formats de prix ──────────────────────────────────────
def test_jsonld_simple(donnees):
    offres = prix.extraire_offres(PAGE_JSONLD, "https://exemple.test/p")
    assert len(offres) == 1
    o = offres[0]
    assert o["designation"] == "Switch 24 ports PoE exemple"
    assert o["marque"] == "MarqueExemple" and o["reference"] == "SW-24-EX"
    assert o["prix"] == prix.decimal.Decimal("1250.50")
    assert o["devise"] == "EUR" and o["stock"] == "en stock"


def test_jsonld_graph_aggregate(donnees):
    offres = prix.extraire_offres(PAGE_GRAPH, "https://exemple.test/p")
    assert len(offres) == 1
    assert offres[0]["prix"] == 300 and offres[0]["a_partir_de"] is True
    assert offres[0]["reference"] == "OND-1"


def test_jsonld_casse_puis_meta(donnees):
    offres = prix.extraire_offres(PAGE_CASSEE, "https://exemple.test/p")
    assert offres[0]["prix"] == 385000
    assert offres[0]["devise"] == "XOF"
    assert offres[0]["designation"] == "Copieur exemple"


def test_microdonnees(donnees):
    offres = prix.extraire_offres(PAGE_MICRO, "https://exemple.test/p")
    assert offres[0]["prix"] == prix.decimal.Decimal("1250.50")
    assert offres[0]["reference"] == "IMP-9"


def test_carte_produit(donnees):
    offres = prix.extraire_offres(PAGE_CARTE, "https://exemple.test/")
    assert offres[0]["designation"] == "Switch exemple carte"
    assert offres[0]["prix"] == 385000
    assert offres[0]["url"].endswith("/produits/switch-exemple.html")


@pytest.mark.parametrize("texte,attendu", [
    ("385 000", 385000), ("385.000", 385000), ("1 250,50", "1250.50")])
def test_formats_prix(texte, attendu):
    assert prix._decimal_prix(texte) == prix.decimal.Decimal(str(attendu))


def test_plusieurs_prix_a_choisir(donnees):
    page = PAGE_JSONLD.replace(
        '"offers":{"@type":"Offer","price":"1250.50"',
        '"offers":[{"@type":"Offer","price":"100","priceCurrency":"EUR"},'
        '{"@type":"Offer","price":"200","priceCurrency":"EUR"}] ,'
        '"x":{"price":"1250.50"')
    offres = prix.extraire_offres(page, "https://exemple.test/p")
    assert offres[0]["prix"] is None and offres[0]["a_choisir"] is True


# ── 3-4. refus, adresse locale, redirection ────────────────────────────────
def test_403_a_ouvrir_un_seul_appel(donnees):
    ecrire_sites()
    appels = []

    def lire(url, delai=10):
        appels.append(url)
        raise prix._RefusSite(url, "le site refuse la lecture (réponse 403)")

    r = prix.chercher({"mots": "switch"}, lire_page=lire)
    assert r["offres"] == [] and len(appels) == 1
    assert r["a_ouvrir"] == [{
        "site": "Fournisseur Exemple", "a_ouvrir": True,
        "url": "https://exemple.test/recherche?q=switch"}]


def test_page_anti_robot_a_ouvrir(donnees, monkeypatch):
    ecrire_sites()
    page = ("<html><head><title>Attention Required</title></head>"
            "<body>Checking your browser before accessing.</body></html>")

    class FausseReponse:
        headers = type("H", (), {
            "get_content_type": lambda self: "text/html"})()

        def read(self, n):
            return page.encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class FauxOuvreur:
        def open(self, requete, timeout=None):
            return FausseReponse()

    monkeypatch.setattr(prix.page_securite, "valider_url",
                        lambda url, **kw: url)
    monkeypatch.setattr(prix.urllib.request, "build_opener",
                        lambda *a: FauxOuvreur())
    with pytest.raises(prix._RefusSite):
        prix._lire_page_secure("https://exemple.test/produit")


def test_adresse_locale_refusee(donnees):
    with pytest.raises(prix.Erreur):
        prix.lire({"url": "https://127.0.0.1/produit"})
    with pytest.raises(prix.Erreur):
        prix.lire({"url": "http://exemple.test/produit"})


def test_redirection_autre_site_refusee(donnees):
    gestionnaire = prix._RedirectionSure()

    class Requete:
        full_url = "https://exemple.test/produit"

    with pytest.raises(prix.Erreur):
        gestionnaire.redirect_request(
            Requete(), None, 302, "Found", {},
            "https://autre-exemple.test/produit")
    with pytest.raises(prix.Erreur):
        gestionnaire.redirect_request(
            Requete(), None, 302, "Found", {},
            "http://exemple.test/produit")


def test_chercher_sans_site(donnees):
    with pytest.raises(prix.Erreur, match="aucun site fournisseur"):
        prix.chercher({"mots": "switch"}, lire_page=lambda u, d=10: "")


def test_chercher_offre_complete(donnees):
    ecrire_sites()
    r = prix.chercher({"mots": "switch 24"},
                      lire_page=lambda u, d=10: PAGE_JSONLD)
    assert len(r["offres"]) == 1
    o = r["offres"][0]
    assert o["fournisseur"] == "Fournisseur Exemple" and o["taxe"] == "ht"
    assert o["prix"] == 1250.5 and o["devise"] == "EUR"
    # 1250,50 × 655,957 = 820 274,22… -> 820 274
    assert o["prix_xof"] == 820274 and o["taux"] == 655.957
    assert o["cle"] == "ref:sw24ex"


# ── 5. devises ──────────────────────────────────────────────────────────────
def test_euro_fixe_sans_reseau(donnees):
    xof, taux, date = prix.convertir_xof(
        prix.decimal.Decimal(100), "EUR",
        telecharger=lambda: (_ for _ in ()).throw(AssertionError))
    assert xof == prix.decimal.Decimal("65595.7")
    assert taux == prix.decimal.Decimal("655.957") and date == "fixe"


def test_dollar_par_bce_et_cache(donnees):
    appels = []

    def telecharger():
        appels.append(1)
        return {"date_cours": "2027-01-04", "taux": {"USD": "1.25"}}

    xof, taux, date = prix.convertir_xof(
        prix.decimal.Decimal(100), "USD", telecharger=telecharger)
    # 100 USD = 80 EUR = 52 476,56 XOF
    assert xof == prix.decimal.Decimal("52476.56")
    assert date == "2027-01-04"
    # Deuxième fois : cache de 24 h, aucun nouvel appel.
    prix.convertir_xof(prix.decimal.Decimal(100), "USD",
                       telecharger=telecharger)
    assert len(appels) == 1


def test_cours_absent_pas_de_conversion(donnees):
    xof, taux, phrase = prix.convertir_xof(
        prix.decimal.Decimal(100), "USD",
        telecharger=lambda: (_ for _ in ()).throw(OSError("panne")))
    assert xof is None and taux is None
    assert "pas de conversion" in phrase


def test_cours_ancien_garde_avec_sa_date(donnees):
    prix._assurer()
    Path(prix._chemin("taux.json")).write_text(json.dumps({
        "recuperation": "2026-01-01T00:00:00",
        "date_cours": "2025-12-31", "taux": {"USD": "1.25"}}),
        encoding="utf-8")
    xof, _taux, date = prix.convertir_xof(
        prix.decimal.Decimal(100), "USD",
        telecharger=lambda: (_ for _ in ()).throw(OSError("panne")),
        maintenant=datetime.datetime(2027, 1, 5))
    assert xof is not None and date == "2025-12-31"


# ── 6. calcul du prix de vente ──────────────────────────────────────────────
def test_calcul_complet(donnees):
    r = prix.calculer({
        "achat": 100000, "devise": "XOF", "taxe": "ht",
        "transport": 10000, "douane_pct": 10, "marge_pct": 25,
        "arrondi": 100})
    assert r["achat_ht_xof"] == 100000 and r["douane"] == 11000
    assert r["cout"] == 121000
    assert r["vente_ht"] == 151300      # 121000 × 1,25 = 151250 -> 151300
    assert r["benefice"] == 30300
    assert r["avertissements"] == []


def test_calcul_ttc_ramene_ht(donnees):
    r = prix.calculer({
        "achat": 118000, "devise": "XOF", "taxe": "ttc",
        "tva_achat_pct": 18, "transport": 0, "douane_pct": 0,
        "marge_pct": 10})
    assert r["achat_ht_xof"] == 100000 and r["vente_ht"] == 110000


def test_transport_vide_different_de_zero(donnees):
    vide = prix.calculer({"achat": 100000, "devise": "XOF", "taxe": "ht",
                          "transport": "", "douane_pct": "",
                          "marge_pct": 10})
    assert "transport non compris" in vide["avertissements"]
    assert "douane non comprise" in vide["avertissements"]
    zero = prix.calculer({"achat": 100000, "devise": "XOF", "taxe": "ht",
                          "transport": 0, "douane_pct": 0,
                          "marge_pct": 10})
    assert zero["avertissements"] == []
    assert vide["vente_ht"] == zero["vente_ht"]


def test_marge_absente_et_taxe_inconnue(donnees):
    with pytest.raises(prix.Erreur, match="marge manquante"):
        prix.calculer({"achat": 1000, "devise": "XOF", "taxe": "ht"})
    with pytest.raises(prix.Erreur, match="HT ou TTC"):
        prix.calculer({"achat": 1000, "devise": "XOF", "taxe": "inconnu",
                       "marge_pct": 10})


def test_marge_reglage_et_categorie(donnees):
    ecrire_sites(reglages={"marge_pct": 20, "arrondi": 500,
                           "tva_achat_pct": 18,
                           "marges_categories": [
                               {"categorie": "Réseau", "marge_pct": 30}]})
    general = prix.calculer({"achat": 100000, "devise": "XOF",
                             "taxe": "ht", "transport": 0,
                             "douane_pct": 0})
    assert general["marge_pct"] == 20 and general["vente_ht"] == 120000
    reseau = prix.calculer({"achat": 100000, "devise": "XOF",
                            "taxe": "ht", "transport": 0, "douane_pct": 0,
                            "categorie": "réseau"})
    assert reseau["marge_pct"] == 30 and reseau["vente_ht"] == 130000


# ── 7. historique ───────────────────────────────────────────────────────────
def offre_test(**kw):
    base = {"designation": "Switch exemple", "reference": "SW-24-EX",
            "fournisseur": "Fournisseur Exemple",
            "url": "https://exemple.test/produit/sw-24",
            "prix": 100000, "devise": "XOF", "taxe": "ht",
            "date": "2027-01-05T10:00", "lu_par": "code"}
    base.update(kw)
    return base


def test_historique_doublon_evolution(donnees):
    r1 = prix.noter({"offres": [offre_test()]})
    assert r1["ajoutees"] == 1
    r2 = prix.noter({"offres": [offre_test(date="2027-01-05T18:00")]})
    assert r2["ajoutees"] == 0 and r2["doublons"] == 1
    prix.noter({"offres": [offre_test(prix=110000,
                                      date="2027-02-01T10:00")]})
    h = prix.historique({"cle": "ref:sw24ex"},
                        maintenant=datetime.datetime(2027, 2, 2))
    assert [o["prix"] for o in h["offres"]] == [110000, 100000]
    assert h["offres"][0]["evolution_pct"] == 10
    assert h["offres"][0]["a_reverifier"] is False


def test_historique_30_jours_et_ht_ttc(donnees):
    prix.noter({"offres": [offre_test()]})
    prix.noter({"offres": [offre_test(prix=118000, taxe="ttc",
                                      date="2027-02-01T10:00")]})
    h = prix.historique({"mots": "switch"},
                        maintenant=datetime.datetime(2027, 3, 1))
    par_taxe = {o["taxe"]: o for o in h["offres"]}
    # HT jamais comparé à TTC : pas d'évolution pour l'offre TTC.
    assert par_taxe["ttc"]["evolution_pct"] is None
    assert par_taxe["ht"]["a_reverifier"] is True     # > 30 jours


def test_noter_refus_sans_prix_adresse_devise(donnees):
    for champ in ("prix", "url", "devise"):
        offre = offre_test()
        offre[champ] = "" if champ != "prix" else None
        with pytest.raises(prix.Erreur):
            prix.noter({"offres": [offre]})


def test_historique_abime_mis_de_cote(donnees):
    prix._assurer()
    chemin = Path(prix._chemin("historique.json"))
    chemin.write_text("{abîmé", encoding="utf-8")
    r = prix.noter({"offres": [offre_test()]})
    assert r["ajoutees"] == 1
    assert list(chemin.parent.glob("historique.json.abime-*"))
    assert prix.historique({})["offres"]


def test_lu_par_sam_a_verifier(donnees):
    r = prix.noter({"offres": [offre_test(lu_par="sam")]})
    assert r["offres"][0]["a_verifier"] is True


# ── 8. secret : rien dans le devis ──────────────────────────────────────────
def test_secret_jamais_dans_le_devis(donnees):
    calcul = prix.calculer({
        "achat": 123456, "devise": "XOF", "taxe": "ht",
        "transport": 7777, "douane_pct": 13, "marge_pct": 37,
        "arrondi": 100})
    prix.noter({"offres": [{**offre_test(prix=123456),
                            "lien_devis": {
                                "brouillon_id": "",
                                "designation": "Switch exemple",
                                "quantite": 1,
                                "prix_unitaire": calcul["vente_ht"]}}]})
    ligne = {"designation": "Switch exemple", "detail": "Réf. SW-24-EX",
             "quantite": 1, "prix_unitaire": calcul["vente_ht"]}
    donnees_devis = {"client": {"nom": "Client Exemple"},
                     "objet": "Équipement réseau", "date": "2027-01-05",
                     "lignes": [ligne]}
    r = documents.creer_document("devis", donnees_devis,
                                 formats=["word", "excel"])
    apercu = documents.apercu_donnees("devis", donnees_devis)
    secrets = ["123456", "123 456", "7777", "7 777",
               documents.formater_montant(calcul["benefice"]),
               documents.formater_montant(calcul["cout"]),
               "37 %", "marge_pct", "marge :", "douane", "bénéfice"]
    with zipfile.ZipFile(r["chemin_word"]) as z:
        word = z.read("word/document.xml").decode("utf-8")
    with zipfile.ZipFile(r["chemin_excel"]) as z:
        excel = " ".join(
            z.read(nom).decode("utf-8", errors="replace")
            for nom in z.namelist() if nom.endswith(".xml"))
    json_devis = Path(r["chemin_json"]).read_text(encoding="utf-8")
    for texte in (word, excel, json_devis, apercu["html"]):
        for secret in secrets:
            assert secret.lower() not in texte.lower(), secret
    assert documents.formater_montant(calcul["vente_ht"]) in word
    # Le lien ligne <-> offre, lui, est bien dans prix/.
    historique = json.loads(
        Path(prix._chemin("historique.json")).read_text(encoding="utf-8"))
    assert historique["liens_devis"][0]["prix_unitaire"] \
        == calcul["vente_ht"]


# ── 9. commandes réservées à l'appli ────────────────────────────────────────
def test_reservees_refusees_sans_appli(donnees):
    with pytest.raises(prix.Erreur, match="réservé"):
        prix.fournisseurs_ecrire({"sites": []})
    with pytest.raises(prix.Erreur, match="réservé"):
        prix.oublier({"id": "x"})


def test_reservees_avec_appli(appli):
    r = prix.fournisseurs_ecrire({"sites": [{
        "nom": "Fournisseur Exemple", "adresse": "exemple.test",
        "prix": "ttc", "devise": "xof", "pays": "Exemple"}],
        "reglages": {"marge_pct": "", "arrondi": 100}})
    assert r["sites"][0]["adresse"] == "https://exemple.test"
    assert r["reglages"]["marge_pct"] == ""
    note = prix.noter({"offres": [offre_test()]})
    identifiant = note["offres"][0]["id"]
    assert prix.oublier({"id": identifiant}) == {"oublie": True}
    assert prix.historique({})["offres"] == []


def test_fournisseurs_validation(appli):
    with pytest.raises(prix.Erreur, match="200 sites"):
        prix.fournisseurs_ecrire({"sites": [
            {"adresse": "exemple.test"}] * 201})
    with pytest.raises(prix.Erreur, match="mots"):
        prix.fournisseurs_ecrire({"sites": [{
            "adresse": "https://exemple.test",
            "recherche": "https://exemple.test/recherche"}]})
    with pytest.raises(prix.Erreur, match="https"):
        prix.fournisseurs_ecrire({"sites": [{
            "adresse": "http://exemple.test"}]})


# ── corrections après relecture ─────────────────────────────────────────────
def test_503_est_un_refus(donnees, monkeypatch):
    class Ouvreur:
        def open(self, requete, timeout=None):
            raise prix.urllib.error.HTTPError(requete.full_url, 503, "", {}, None)

    monkeypatch.setattr(prix.page_securite, "valider_url", lambda url, **kw: url)
    monkeypatch.setattr(prix.urllib.request, "build_opener", lambda *a: Ouvreur())
    with pytest.raises(prix._RefusSite):
        prix._lire_page_secure("https://exemple.test/produit")


def test_produits_hors_sujet_ecartes():
    offres = [{"designation": d} for d in
              ("Cafetière 12 tasses", "Switch 8 ports", "Switch PoE 24 ports")]
    gardees = prix._pertinentes(offres, "switch 24 ports")
    assert [o["designation"] for o in gardees] == ["Switch PoE 24 ports", "Switch 8 ports"]


def test_numero_de_magasin_ne_melange_pas_deux_produits():
    assert prix.cle_produit("1024", "Switch 24") != prix.cle_produit("1024", "Clavier")
    assert prix.cle_produit("SW-24", "A") == prix.cle_produit("sw24", "B")


def test_tva_du_pays_jamais_prise_pour_un_prix_en_euros(donnees):
    ecrire_sites()
    base = {"achat": 120, "devise": "EUR", "taxe": "ttc", "marge_pct": 0}
    with pytest.raises(prix.Erreur, match="TVA du pays"):
        prix.calculer(base)
    r = prix.calculer({**base, "tva_achat_pct": 20})
    assert r["achat_ht_xof"] == 65596
