"""Lot 19-57 (partie Python) : photo des cartes et état de preuve.

Aucun réseau, aucun modèle : résolveur injecté, exemples inventés.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import agents_outils as outils  # noqa: E402
import cartes_meta  # noqa: E402
import images_pages  # noqa: E402
import page_service  # noqa: E402

PUBLIC = lambda hote: ["203.0.113.10"]          # adresse publique inventée
PRIVE = lambda hote: ["192.168.1.5"]


def page_html(jsonld="", og="", twitter=""):
    morceaux = ["<html><head><title>Produit exemple</title>"]
    if jsonld:
        morceaux.append(
            f'<script type="application/ld+json">{jsonld}</script>')
    if og:
        morceaux.append(f'<meta property="og:image" content="{og}">')
    if twitter:
        morceaux.append(f'<meta name="twitter:image" content="{twitter}">')
    morceaux.append("</head><body><p>450 000 FCFA</p></body></html>")
    return "".join(morceaux)


def extraire(html, url="https://boutique.exemple/produit", resolveur=PUBLIC):
    return images_pages.extraire_image(
        images_pages.balises_depuis_html(html), url, resolveur=resolveur)


# ── photo : extraction ────────────────────────────────────────────────
def test_jsonld_produit_avant_og_et_twitter():
    html = page_html(
        jsonld=json.dumps({"@type": "Product",
                           "image": "https://boutique.exemple/produit.jpg"}),
        og="https://boutique.exemple/og.jpg",
        twitter="https://boutique.exemple/twitter.jpg")
    assert extraire(html) == "https://boutique.exemple/produit.jpg"


def test_og_avant_twitter_et_jsonld_non_produit_ignore():
    html = page_html(
        jsonld=json.dumps({"@type": "WebSite",
                           "image": "https://boutique.exemple/logo.jpg"}),
        og="https://boutique.exemple/og.jpg",
        twitter="https://boutique.exemple/twitter.jpg")
    assert extraire(html) == "https://boutique.exemple/og.jpg"
    assert extraire(page_html(
        twitter="https://boutique.exemple/twitter.jpg")) == \
        "https://boutique.exemple/twitter.jpg"


def test_jsonld_graph_et_image_objet():
    html = page_html(jsonld=json.dumps({"@graph": [
        {"@type": "WebPage"},
        {"@type": ["Product"],
         "image": [{"url": "https://boutique.exemple/p.jpg"}]}]}))
    assert extraire(html) == "https://boutique.exemple/p.jpg"


def test_adresse_relative_rendue_complete():
    assert extraire(page_html(og="/photos/p.jpg")) == \
        "https://boutique.exemple/photos/p.jpg"
    assert extraire(page_html(og="//cdn.exemple/p.jpg")) == \
        "https://cdn.exemple/p.jpg"


def test_http_refuse():
    assert extraire(page_html(og="http://boutique.exemple/p.jpg")) == ""
    # Une adresse refusée laisse la suivante, dans l'ordre.
    html = page_html(
        jsonld=json.dumps({"@type": "Product",
                           "image": "http://boutique.exemple/p.jpg"}),
        og="https://boutique.exemple/og.jpg")
    assert extraire(html) == "https://boutique.exemple/og.jpg"


def test_adresse_privee_refusee():
    assert extraire(page_html(og="https://boutique.exemple/p.jpg"),
                    resolveur=PRIVE) == ""
    assert extraire(page_html(og="https://192.168.1.5/p.jpg")) == ""
    assert extraire(page_html(og="https://localhost/p.jpg")) == ""


# ── photo : stockage ──────────────────────────────────────────────────
def test_image_generale_du_site_ecartee(tmp_path):
    donnees = str(tmp_path)
    image = "https://boutique.exemple/banniere.jpg"
    images_pages.noter("https://boutique.exemple/a", image, donnees)
    assert images_pages.image_pour("https://boutique.exemple/a",
                                   donnees) == image
    # Même image, autre page du même site (www compris) : générale,
    # utilisée pour aucune des deux.
    images_pages.noter("https://www.boutique.exemple/b", image, donnees)
    assert images_pages.image_pour("https://boutique.exemple/a",
                                   donnees) == ""
    assert images_pages.image_pour("https://www.boutique.exemple/b",
                                   donnees) == ""
    # La page b change de photo : celle de a redevient utilisable.
    images_pages.noter("https://www.boutique.exemple/b",
                       "https://boutique.exemple/b.jpg", donnees)
    assert images_pages.image_pour("https://boutique.exemple/a",
                                   donnees) == image
    # Même image sur un autre site : pas générale.
    images_pages.noter("https://autre.exemple/a", image, donnees)
    assert images_pages.image_pour("https://autre.exemple/a",
                                   donnees) == image


def test_limite_400_les_plus_anciennes_sortent(tmp_path):
    donnees = str(tmp_path)
    for i in range(405):
        images_pages.noter(f"https://boutique.exemple/p{i}",
                           f"https://boutique.exemple/p{i}.jpg", donnees)
    entrees = images_pages.charger(donnees)
    assert len(entrees) == 400
    assert images_pages.image_pour("https://boutique.exemple/p0",
                                   donnees) == ""
    assert images_pages.image_pour("https://boutique.exemple/p404",
                                   donnees) == \
        "https://boutique.exemple/p404.jpg"


def test_fichier_abime_repart_de_zero(tmp_path):
    (tmp_path / "images_pages.json").write_text("pas du json {{{",
                                               encoding="utf-8")
    assert images_pages.charger(str(tmp_path)) == []
    assert images_pages.image_pour("https://boutique.exemple/a",
                                   str(tmp_path)) == ""
    gardee = images_pages.noter_page(
        "https://boutique.exemple/a",
        html=page_html(og="https://boutique.exemple/p.jpg"),
        donnees=str(tmp_path), resolveur=PUBLIC)
    assert gardee == "https://boutique.exemple/p.jpg"
    assert images_pages.image_pour("https://boutique.exemple/a",
                                   str(tmp_path)) == gardee


def test_seules_les_adresses_sont_gardees(tmp_path):
    images_pages.noter_page(
        "https://boutique.exemple/a",
        html=page_html(og="https://boutique.exemple/p.jpg"),
        donnees=str(tmp_path), resolveur=PUBLIC)
    brut = json.loads((tmp_path / "images_pages.json").read_text(
        encoding="utf-8"))
    assert brut == {"entrees": [{
        "url": "https://boutique.exemple/a",
        "image": "https://boutique.exemple/p.jpg", "generale": False}]}


# ── photo : panne sans effet sur la lecture ───────────────────────────
def test_panne_photo_sans_effet_lecture_agent(monkeypatch):
    def panne(*a, **kw):
        raise RuntimeError("panne exemple")
    monkeypatch.setattr(outils.images_pages, "noter_page", panne)
    ctx = outils.ContexteOutils(
        "web", ("internet",), noms_clients=[],
        injections={"page_html": lambda u: page_html(
            og="https://boutique.exemple/p.jpg")})
    r = outils.executer(ctx, "page_lire",
                        {"url": "https://boutique.exemple/a"})
    assert "450 000 FCFA" in r["texte"]
    assert r["sources"] == [{"titre": "Produit exemple",
                             "url": "https://boutique.exemple/a"}]


class FauxNavigateur:
    def __init__(self, page):
        self.page = page
        self.dernier_statut = 200

    async def instantane(self):
        return dict(self.page)

    def url_actuelle(self):
        return self.page["url"]


def service_page(tmp_path, page):
    return page_service.ServicePage(
        "jeton-exemple", donnees=str(tmp_path),
        navigateur=FauxNavigateur(page), resolveur=PUBLIC)


PAGE_SANS_FENETRE = {
    "titre": "Produit exemple", "url": "https://boutique.exemple/a",
    "texte": "Produit exemple 450 000 FCFA", "elements": [],
    "balises": {"jsonld": [], "og": "https://boutique.exemple/p.jpg",
                "twitter": ""}}


def test_photo_depuis_instantane_page_sans_fenetre(tmp_path):
    texte, _page = asyncio.run(
        service_page(tmp_path, PAGE_SANS_FENETRE)._lire_page())
    assert "450 000 FCFA" in texte
    assert images_pages.image_pour("https://boutique.exemple/a",
                                   str(tmp_path)) == \
        "https://boutique.exemple/p.jpg"


def test_panne_photo_sans_effet_page_sans_fenetre(tmp_path, monkeypatch):
    def panne(*a, **kw):
        raise RuntimeError("panne exemple")
    monkeypatch.setattr(page_service.images_pages, "noter_page", panne)
    texte, _page = asyncio.run(
        service_page(tmp_path, PAGE_SANS_FENETRE)._lire_page())
    assert "450 000 FCFA" in texte


# ── preuve : textes lus par adresse ───────────────────────────────────
LU_AGENT = ("【INFORMATION LUE】\nPage : Produit exemple\n"
            "Adresse : https://boutique.exemple/a\n\n"
            "Produit exemple : 1.250.000 F CFA\n【FIN DE L'INFORMATION LUE】")
LU_PAGE = ("Titre : Produit exemple\n"
           "Adresse : https://boutique.exemple/a\n"
           "Texte, partie 1 sur 1 :\nProduit exemple 1250000 XOF\n(fin du texte lu)\n")


def fiche(valeur="1 250 000 FCFA", url="https://boutique.exemple/a",
          details=None):
    carte = {"type": "fiche", "titre": "Produit exemple",
             "valeur": valeur, "url": url}
    if details:
        carte["details"] = details
    return ":::carte " + json.dumps(carte, ensure_ascii=False) + " :::"


def meta(reponse, textes=(), non_verifie=(), image_pour=None):
    return cartes_meta.meta_cartes(
        reponse, cartes_meta.textes_par_url(textes),
        non_verifie=non_verifie, image_pour=image_pour)


def test_prix_vu_autre_ecriture():
    for lu in (LU_AGENT, LU_PAGE):
        entrees = meta(fiche(), [lu])
        assert entrees == [{"url": "https://boutique.exemple/a",
                            "valeur": "1 250 000 FCFA", "image": "",
                            "prix": "vu"}]


def test_prix_absent_a_verifier():
    lu = LU_AGENT.replace("1.250.000 F CFA", "prix sur demande")
    assert meta(fiche(), [lu])[0]["prix"] == "a_verifier"
    assert meta(fiche(), [])[0]["prix"] == "a_verifier"


def test_prix_vu_sur_une_autre_page_ne_compte_pas():
    autre = LU_AGENT.replace("boutique.exemple/a", "boutique.exemple/b")
    assert meta(fiche(), [autre])[0]["prix"] == "a_verifier"


LISTE = ("Titre : Onduleurs 10 kVA\nAdresse : https://www.boutique.exemple/liste\n"
         "Texte, partie 1 sur 1 :\nMarques Alpha Beta Onduleurs 10 KVA "
         "Onduleur 10KVA Monophasé Alpha - ECO Plus Batteries internes "
         "1 999 000 F CFA 1 999 000 F CFA TTC 0 F CFA Taxes En stock "
         "Onduleur 10 KVA Beta T200 2 299 000 F CFA 2 299 000 F CFA TTC "
         "En stock Onduleur 10 KVA Beta T300 3 399 000 F CFA\n(fin du texte lu)\n")


def etat_liste(titre, valeur, textes=(LISTE,), **kw):
    carte = fiche(valeur=valeur).replace("Produit exemple", titre)
    return meta(carte, textes, **kw)[0]["prix"]


def test_prix_vu_sur_la_liste_du_site():
    alpha = "Onduleur Alpha ECO Plus 10 kVA monophasé"
    assert etat_liste(alpha, "1 999 000 F CFA") == "vu_liste"
    assert etat_liste("Beta T300", "3 399 000 FCFA") == "vu_liste"
    # Le prix du voisin, un prix absent, un nom absent ou trop court.
    assert etat_liste("Beta T200", "3 399 000 FCFA") == "a_verifier"
    assert etat_liste("Beta T300", "2 299 000 FCFA") == "a_verifier"
    assert etat_liste(alpha, "5 789 000 FCFA") == "a_verifier"
    assert etat_liste("Onduleur Gamma 10 kVA", "1 999 000 FCFA") == "a_verifier"
    assert etat_liste("Onduleur", "1 999 000 FCFA") == "a_verifier"
    # Autre site, valeur déjà douteuse, page du produit lue sans ce prix.
    assert etat_liste(alpha, "1 999 000 FCFA", [
        LISTE.replace("boutique.exemple", "autre.exemple")]) == "a_verifier"
    assert etat_liste(alpha, "1 999 000 FCFA",
                      non_verifie=["1999000 XOF"]) == "a_verifier"
    assert etat_liste(alpha, "1 999 000 FCFA", [LISTE, LU_PAGE]) == "a_verifier"


def test_avec_ou_sans_www_meme_page():
    lu = LU_PAGE.replace("https://", "https://www.")
    assert meta(fiche(), [lu])[0]["prix"] == "vu"
    assert images_pages.normaliser_url("https://www.ci/a") == "https://www.ci/a"


def test_lien_long_entier_ou_dit_coupe():
    ligne = page_service._ligne_element
    lien = "https://a.test/" + "x" * 120
    assert ligne({"n": 1, "href": lien}).endswith(lien)
    assert "coupée" in ligne({"n": 1, "href": lien + "y" * 200})


def test_ce_qui_suit_la_page_ne_compte_pas():
    assert outils.MARQUE_FIN in LU_AGENT and page_service.FIN_TEXTE_LU in LU_PAGE
    for lu in (LU_AGENT.replace("1.250.000 F CFA", "sur demande"),
               LU_PAGE.replace("1250000 XOF", "sur demande")):
        assert meta(fiche(), [lu + "\nAutre site : 1 250 000 FCFA"])[0]["prix"] \
            == "a_verifier"
    # Sortie coupée, ou en-tête d'une autre page recopié dans un texte.
    assert meta(fiche(), [LU_PAGE.split("(fin")[0]])[0]["prix"] == "a_verifier"
    piege = LU_AGENT.replace("exemple/a", "exemple/b").replace(
        "Produit exemple :", "\nPage : X\nAdresse : https://boutique.exemple/a\n")
    assert meta(fiche(), [piege])[0]["prix"] == "a_verifier"
    # Deux pages dans la même sortie : chacune la sienne.
    deux = LU_PAGE.replace("exemple/a", "exemple/b") + LU_PAGE
    assert meta(fiche(), [deux])[0]["prix"] == "vu"


def test_vraie_mise_en_forme_de_la_page():
    lu = page_service.formater_page({
        "titre": "X", "url": "https://boutique.exemple/a", "texte": "1 250 000 FCFA",
        "elements": [{"genre": "lien", "libelle": "Autre", "n": 1}]})
    assert meta(fiche(), [lu])[0]["prix"] == "vu"


def test_extrait_de_recherche_et_fiche_collecte_ne_comptent_pas():
    recherche = ("- Produit exemple\n  https://boutique.exemple/a\n"
                 "  1 250 000 FCFA")
    collecte = ("Fiche : Produit exemple\n"
                "Adresse : https://boutique.exemple/a\n\n1 250 000 FCFA")
    assert meta(fiche(), [recherche, collecte])[0]["prix"] == "a_verifier"


def test_prix_converti_pas_vu_sauf_origine_sur_carte_et_page():
    lu = LU_AGENT.replace("1.250.000 F CFA", "1 905,61 €")
    # 1 905,61 € × 655,957 ≈ 1 250 000 XOF : converti, pas vu.
    assert meta(fiche(), [lu])[0]["prix"] == "a_verifier"
    # Origine aussi sur la carte et trouvée sur la page : vu.
    avec_origine = fiche(details=["1 905,61 € sur la page"])
    assert meta(avec_origine, [lu])[0]["prix"] == "vu"


def test_non_verifie_toujours_a_verifier():
    entrees = meta(fiche(), [LU_AGENT], non_verifie=["1250000 XOF"])
    assert entrees[0]["prix"] == "a_verifier"


def test_sans_prix_pas_detat_sans_url_ou_http_ignoree():
    assert meta(fiche(valeur="Sur devis"), [LU_AGENT])[0]["prix"] == ""
    assert meta(fiche(url="")) == []
    assert meta(fiche(url="http://boutique.exemple/a"), [LU_AGENT]) == []
    sans_url = ':::carte {"type":"fiche","titre":"X","valeur":"1 €"} :::'
    assert meta(sans_url, [LU_AGENT]) == []


def test_image_depuis_images_pages_par_url():
    entrees = meta(fiche(), [LU_AGENT],
                   image_pour=lambda url: "https://boutique.exemple/p.jpg")
    assert entrees[0]["image"] == "https://boutique.exemple/p.jpg"
    entrees = meta(fiche(), [LU_AGENT],
                   image_pour=lambda url: "http://boutique.exemple/p.jpg")
    assert entrees[0]["image"] == ""


def test_carte_citee_dans_un_bloc_de_code_ne_compte_pas():
    reponse = "Exemple :\n```\n" + fiche() + "\n```\n" + fiche(
        url="https://boutique.exemple/b")
    entrees = meta(reponse, [LU_AGENT])
    assert [e["url"] for e in entrees] == ["https://boutique.exemple/b"]
    reponse_tilde = "~~~\n" + fiche() + "\n~~~\n"
    assert meta(reponse_tilde, [LU_AGENT]) == []


def test_reponse_corrigee_seule_la_finale_compte():
    # La première réponse (avant correction des chiffres) n'est jamais
    # lue : seule la réponse finale part dans meta.
    corrigee = "Voici.\n" + fiche(valeur="Sur devis")
    entrees = meta(corrigee, [LU_AGENT])
    assert entrees[0]["valeur"] == "Sur devis"
    assert entrees[0]["prix"] == ""


def test_decoupage_formes_de_cartes():
    multi = (':::carte\n{"type":"fiche","titre":"A","valeur":"1 €",'
             '"url":"https://boutique.exemple/a"}\n:::\n'
             ':::carte {"type":"fiche","titre":"B","valeur":"2 €",'
             '"url":"https://boutique.exemple/b"} :::\n'
             ':::carte {"type":"sources","liens":[]} :::\n'
             ':::carte [{"type":"fiche","titre":"C","valeur":"3 €",'
             '"url":"https://boutique.exemple/c"},'
             '{"type":"fiche","titre":"D","valeur":"4 €",'
             '"url":"https://boutique.exemple/d"}] :::\n'
             ':::carte {"type":"fiche","titre":"jamais fermée"')
    entrees = meta(multi)
    assert [e["valeur"] for e in entrees] == ["1 €", "2 €", "3 €", "4 €"]


def test_vingt_cartes_au_plus():
    reponse = "\n".join(
        fiche(url=f"https://boutique.exemple/p{i}") for i in range(25))
    assert len(meta(reponse)) == 20


def test_pont_produit_meta_cartes(tmp_path, monkeypatch):
    # Production à la fin du tour : textes lus de la discussion
    # (messages computer) + lectures des agents, photo gardée.
    from types import SimpleNamespace
    from bridge import Pont
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    images_pages.noter("https://boutique.exemple/a",
                       "https://boutique.exemple/p.jpg", str(tmp_path))
    pont = Pont.__new__(Pont)
    pont.interpreter = SimpleNamespace(messages=[
        {"role": "user", "content": "compare"},
        {"role": "computer", "type": "console", "content": LU_PAGE}])
    pont.agents_tour = {"resultats": [{"lu": [LU_AGENT]}]}
    entrees = Pont._cartes_valides(
        pont._cartes_meta("Voici.\n" + fiche(), []))
    assert entrees == [{"url": "https://boutique.exemple/a",
                        "valeur": "1 250 000 FCFA",
                        "image": "https://boutique.exemple/p.jpg",
                        "prix": "vu"}]
    # Sans carte : rien, et une panne ne casse pas la réponse.
    assert pont._cartes_meta("Réponse simple.", []) == []


# ── filtre meta du pont ───────────────────────────────────────────────
def test_filtre_meta_cartes():
    from bridge import Pont
    brut = [
        {"url": "https://boutique.exemple/a", "valeur": "1 €",
         "image": "https://boutique.exemple/p.jpg", "prix": "vu",
         "autre": "jeté"},
        {"url": "http://boutique.exemple/b", "valeur": "2 €",
         "image": "", "prix": "vu"},
        {"url": "https://boutique.exemple/c", "valeur": 3,
         "image": "http://boutique.exemple/p.jpg", "prix": "sûr"},
        "pas un dict",
    ] + [{"url": f"https://boutique.exemple/p{i}", "valeur": "",
          "image": "", "prix": ""} for i in range(25)]
    propres = Pont._cartes_valides(brut)
    assert len(propres) == 20
    assert propres[0] == {"url": "https://boutique.exemple/a",
                          "valeur": "1 €",
                          "image": "https://boutique.exemple/p.jpg",
                          "prix": "vu"}
    assert propres[1] == {"url": "https://boutique.exemple/c",
                          "valeur": "", "image": "", "prix": ""}
    # Gardée avec la discussion, relue à la réouverture ; ancienne
    # discussion sans cartes : rien, pas d'erreur.
    metas = Pont._metas_valides(
        {"cle1": {"temps": 1.0, "cartes": brut},
         "cle2": {"temps": 2.0}})
    assert metas["cle1"]["cartes"] == propres
    assert "cartes" not in metas["cle2"]
