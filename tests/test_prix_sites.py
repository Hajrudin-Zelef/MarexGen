"""Lot 19-54 : choix des sites pour une demande (sites inventés)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import prix  # noqa: E402
import prix_sites  # noqa: E402


def site(nom, *rayons, genre="boutique", mots=()):
    return {"nom": nom, "adresse": f"https://{nom}.example", "genre": genre,
            "rayons": list(rayons), "mots": list(mots)}


def noms(liste):
    return [s["nom"] for s in liste]


LISTE = [site("pc", "informatique"), site("tel", "telephonie"),
         site("energie", "energie", mots=["onduleur APC"]),
         site("mixte", "informatique", "energie"),
         site("installateur", "solaire", "energie", genre="contact"),
         site("seconde", "informatique", genre="occasion"),
         site("compare", genre="comparateur"),
         site("tout", "generaliste")]


def test_le_rayon_decide():
    lus, contacts = prix_sites.choisir(LISTE, "Onduleurs 10 kVA online")
    assert noms(lus) == ["energie", "mixte", "tout", "compare"]
    assert noms(contacts) == ["installateur"]


def test_occasion_seulement_si_demandee():
    assert "seconde" not in noms(prix_sites.choisir(LISTE, "pc portable")[0])
    assert noms(prix_sites.choisir(LISTE, "pc portable occasion")[0])[0] == "seconde"


def test_huit_au_plus_et_ordre_de_l_utilisateur():
    beaucoup = [site(f"s{i}", "reseau") for i in range(40)]
    lus, _ = prix_sites.choisir(beaucoup, "switch PoE 24 ports")
    assert noms(lus) == [f"s{i}" for i in range(8)]


def test_une_place_pour_le_comparateur():
    beaucoup = [site(f"s{i}", "reseau") for i in range(9)]
    lus, _ = prix_sites.choisir(
        [site("c1", genre="comparateur"), site("c2", genre="comparateur")] + beaucoup, "switch")
    assert noms(lus) == [f"s{i}" for i in range(7)] + ["c1"]


def test_site_sans_rayon_toujours_lu():
    lus, _ = prix_sites.choisir([site("libre")] + LISTE, "téléviseur")
    assert "libre" in noms(lus)


def test_marque_seule():
    lus, _ = prix_sites.choisir([site("a", "reseau"), site("b", "reseau", mots=["MikroTik"])],
                                "MikroTik RB951")
    assert noms(lus) == ["b"]


def test_chercher_ne_lit_que_les_choisis(monkeypatch):
    sites = [prix._valider_site_fournisseur({
        "nom": s["nom"], "adresse": s["adresse"], "genre": s["genre"],
        "rayons": s["rayons"], "mots": s["mots"],
        "recherche": s["adresse"] + "/r?q={mots}"}) for s in LISTE]
    monkeypatch.setattr(prix, "_lire_fournisseurs",
                        lambda: (sites, {}, []))
    vus = []

    def lire(url, _delai):
        vus.append(url)
        return "<html></html>"
    r = prix.chercher({"mots": "onduleur 3 kVA"}, lire_page=lire)
    assert sorted(u.split("//")[1].split(".")[0] for u in vus) == [
        "compare", "energie", "mixte", "tout"]
    assert r["sites_total"] == 8 and len(r["sites_lus"]) == 4
    assert r["a_contacter"] == [{"site": "installateur",
                                 "url": "https://installateur.example"}]


def test_classement_faux_ou_absent():
    lu = prix._valider_site_fournisseur({
        "adresse": "https://a.example", "genre": "x", "rayons": ["faux", "solaire", 3],
        "mots": "pas une liste"})
    assert (lu["genre"], lu["rayons"], lu["mots"]) == ("boutique", ["solaire"], [])
