"""Lot 19-56 : pages de résultats, sur des gabarits courants (inventées)."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import prix  # noqa: E402
import prix_liste  # noqa: E402

URL = "https://boutique.example/recherche?s=onduleur+10+kVA"
MENU = """<header><a href="/panier">Panier <span class="price">0 F CFA</span></a>
<ul><li><a href="/10-onduleurs">Onduleurs et stabilisateurs</a><li><a href="/11">Câbles électriques</a></ul></header>"""


def page(corps, titre="Rechercher"):
    return (f'<html><head><title>{titre}</title><meta property="og:title" content="{titre}">'
            f"<script>var p='9 999 000 F CFA';</script></head><body>{MENU}{corps}"
            "<footer><p>Livraison 5 000 F CFA</p></footer></body></html>")


def prestashop(nom, montants, n=1, barre=""):
    """Gabarit à microdonnées : une seule page, plusieurs produits."""
    prix_html = "".join(f'<div><span itemprop="price" class="price">{m}</span> <span>{t}</span></div>'
                        for m, t in montants)
    return f"""<article class="product-miniature js-product-miniature" itemscope><div class="thumbnail-container">
    <a href="https://boutique.example/c/{n}-p.html" class="thumbnail"><img src="/i.jpg" alt="{nom}"></a>
    <a href="https://boutique.example/brand/3-aps">Marque distribuée</a>
    <h2 class="product-title" itemprop="name"><a href="https://boutique.example/c/{n}-p.html">{nom}</a></h2>
    <div class="product-price-and-shipping">{barre}{prix_html}</div>
    <a href="/c/{n}-p.html">Ajouter au panier</a><span>En stock</span></div></article>"""


def lire(html, mots="onduleur 10 kVA"):
    return prix._lire_resultats(html, URL, mots)


def test_prestashop_chaque_produit_et_la_bonne_capacite():
    offres, etat, _ = lire(page(
        prestashop("Onduleur 20 KVA - 20000 VA Triphasé", [("7 769 000 F CFA", "TTC")], 1)
        + prestashop("Onduleur 1 KVA - 1000 VA ECO", [("299 000 F CFA", "")], 2)
        + prestashop("Onduleur 10 KVA - 10000 VA Monophasé", [("1 999 000 F CFA", "HT"), ("1 999 000 F CFA", "TTC")], 3)
        + prestashop("Onduleur 10000VA Triphasé", [("4 039 000 F CFA", "TTC")], 4,
                     '<span class="regular-price">4 500 000 F CFA</span>')))
    assert etat == "prix"
    assert [(o["designation"], int(o["prix"]), o["taxe"], o["exacte"]) for o in offres] == [
        ("Onduleur 10 KVA - 10000 VA Monophasé", 1999000, "", True),
        ("Onduleur 10000VA Triphasé", 4039000, "ttc", True)]
    assert offres[0]["url"] == "https://boutique.example/c/3-p.html"
    assert offres[0]["stock"] == "en stock"


def test_ht_et_ttc_differents():
    offres, _, _ = lire(page(prestashop("Onduleur 10 kVA", [("1 000 000 F CFA", "HT"), ("1 180 000 F CFA", "TTC")])))
    assert (int(offres[0]["prix"]), offres[0]["taxe"]) == (1000000, "ht")


def test_shopify():
    def carte(nom, prix_html, n):
        return f"""<li class="grid__item"><div class="card-wrapper product-card-wrapper"><div class="card">
        <div class="card__inner"><h3 class="card__heading"><a href="/products/p{n}?_pos={n}">{nom}</a></h3></div>
        <div class="card__content"><h3 class="card__heading h5"><a href="/products/p{n}?_pos={n}">{nom}</a></h3>
        {prix_html}</div></div></div></li>"""
    solde = """<div class="price price--on-sale"><div class="price__regular"><span class="visually-hidden">Prix habituel</span>
    <span class="price-item price-item--regular">2 000 000 FCFA</span></div><div class="price__sale">
    <span class="visually-hidden">Prix habituel</span><span><s class="price-item">2 300 000 FCFA</s></span>
    <span class="visually-hidden">Prix promotionnel</span><span class="price-item price-item--sale">2 000 000 FCFA</span></div></div>"""
    offres, _, _ = lire(page("<ul>" + carte("Onduleur TopX 1000VA / 600W", solde, 1)
                             + carte("Onduleur TopX 10kVA", solde, 2) + "</ul>"))
    assert [(o["designation"], int(o["prix"])) for o in offres] == [("Onduleur TopX 10kVA", 2000000)]


def test_woocommerce_lien_autour_et_fourchette():
    def carte(nom, montants, n):
        m = " – ".join(f'<span class="woocommerce-Price-amount amount"><bdi>{x}&nbsp;<span>CFA</span></bdi></span>'
                       for x in montants)
        return f"""<li class="product type-product"><a href="https://boutique.example/product/{n}/" class="woocommerce-LoopProduct-link">
        <img src="x.jpg"><h2 class="woocommerce-loop-product__title">{nom}</h2><span class="price">{m}</span></a>
        <a href="?add-to-cart={n}" class="button">Ajouter au panier</a></li>"""
    offres, _, _ = lire(page(carte("ONDULEUR ON-LINE 10KVA", ["2&nbsp;500&nbsp;000"], 1)
                             + carte("Onduleur 10 kVA au choix", ["2,000,000", "3,000,000"], 2)))
    assert [(o["prix"] and int(o["prix"]), o["a_choisir"]) for o in offres] == [(2500000, False), (None, True)]


def test_comparateur_a_partir_de_en_euros():
    offres, _, _ = lire(page("""<div class="r"><a href="/prix/1.html"><img alt=""><div>Level Onduleur en ligne 10KVA/10000W (UPS-2110)</div>
    <div>Onduleur online, 230 V</div><div>à partir de <strong>1 463,93 €</strong></div></a></div>"""))
    assert str(offres[0]["prix"]) == "1463.93" and offres[0]["devise"] == "EUR" and offres[0]["a_partir_de"]


def test_raison_des_pages_sans_prix():
    assert lire(page(prestashop("Cafetière 12 tasses", [("25 000 F CFA", "")])))[1] == "rien"
    assert lire(page("<p>Aucun résultat pour votre recherche.</p>"))[1] == "rien"
    assert lire(page('<h2><a href="/p/1">Onduleur online 10 kVA</a></h2><p>Prix sur demande</p>'))[1] == "sans_prix"
    assert lire('<html><body><div id="app"></div></body></html>')[1] == "illisible"


def test_accord():
    a = prix_liste.accord
    assert a("onduleur 10 kVA", "Groupe électrogène 10 kVA") == 0
    assert a("onduleur 10 kVA", "Onduleur Nitram 15 kVA (15 000 VA) US10015") == 0
    assert a("onduleurs 10kva", "Onduleur 10 000 VA") == 1
    assert 0 < a("onduleur 10 kVA", "Onduleur Easy UPS SRV10KI") < 1
    assert a("toner HP 59A", "Toner HP CF259A noir") == 1
    assert a("disque ssd 1 To", "Disque SSD 1000 Go") == 1
    assert a("disque ssd 1 To", "Disque SSD 512 Go") == 0
    assert a('écran 24"', "Écran LED 24 pouces") == 1
    assert a("iphone 15", "iPhone 14 Pro 150 Go") < 1
    assert a("MikroTik RB951", "Routeur MikroTik RB951Ui-2HnD") == 1


def test_grosse_page_et_page_abimee():
    debut = time.monotonic()
    grosse = page("<div>" * 3000 + "".join(
        prestashop(f"Onduleur 10 kVA modèle {i}", [(f"{i} 000 000 F CFA", "")], i) for i in range(1, 900)))
    assert len(lire(grosse)[0]) == prix_liste.PAR_SITE
    assert time.monotonic() - debut < 8


def test_chercher_suit_chaque_site(monkeypatch):
    sites = [prix._valider_site_fournisseur({"nom": n, "adresse": f"https://{n}.example", "prix": p})
             for n, p in (("cher", "ttc"), ("bas", "inconnu"), ("vide", "ht"), ("refus", "ht"))]
    monkeypatch.setattr(prix, "_lire_fournisseurs", lambda: (sites, {}, []))

    def lire_page(url, _delai):
        if "refus" in url:
            raise prix._RefusSite(url, "non")
        if "vide" in url:
            return page("<p>Aucun produit</p>")
        montant = "3 000 000 F CFA" if "cher" in url else "2 000 000 F CFA"
        return page(prestashop("Onduleur 10 kVA", [(montant, "HT")])).replace(
            "boutique.example", url.split("/")[2])
    etapes = []
    r = prix.chercher({"mots": "onduleur 10 kVA"}, lire_page=lire_page, suivre=etapes.append)
    # Le réglage du site passe avant la page ; le moins cher d'abord.
    assert [(o["fournisseur"], o["prix"], o["taxe"]) for o in r["offres"]] == [
        ("bas", 2000000, "ht"), ("cher", 3000000, "ttc")]
    assert {s["site"]: (s["etat"], s["nombre"]) for s in r["sites"]} == {
        "cher": ("prix", 1), "bas": ("prix", 1), "vide": ("rien", 0), "refus": ("refuse", 0)}
    assert r["erreurs"] == [{"site": "vide", "erreur": "rien trouvé pour ce produit"}]
    assert [s["etat"] for s in etapes[0]["sites"]] == ["attente"] * 4
    assert sorted(e["site"]["site"] for e in etapes[1:]) == ["bas", "cher", "refus", "vide"]


def test_lignes_de_suivi_seulement_si_demandees(monkeypatch, capsys):
    import io
    import json
    monkeypatch.setattr(prix, "chercher", lambda d, suivre=None: (
        suivre and suivre({"sites": []}), {"offres": []})[1])
    for demande, attendues in (({"mots": "x"}, 1), ({"mots": "x", "suivi": "7"}, 2)):
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(demande)))
        assert prix.main(["chercher"]) == 0
        lignes = [json.loads(l) for l in capsys.readouterr().out.splitlines()]
        assert len(lignes) == attendues and lignes[-1] == {"offres": []}
    assert lignes[0] == {"suivi": "7", "etape": {"sites": []}}
