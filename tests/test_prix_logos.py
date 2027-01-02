"""Lot 19-55 : logos des fournisseurs (sites et images inventés)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import page_lecture  # noqa: E402
import prix_logos  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 20


def test_icones_la_plus_nette_d_abord():
    page = """<LINK href='/f.ico' rel="shortcut icon"><link rel=icon sizes=192x192 href="//cdn.example/a.png?w=1&amp;h=2">
    <link rel="icon" sizes="512x512" href="g.png"><link rel="stylesheet" href="x.css">
    <link rel="mask-icon" href="m.svg"><link rel="icon" href="data:,">
    <link rel="apple-touch-icon" href="/w-logo-blue.png">"""
    assert prix_logos.icones_de(page, "https://a.example") == [
        "https://cdn.example/a.png?w=1&h=2", "https://a.example/g.png",
        "https://a.example/f.ico"]


def test_type_lu_dans_les_octets():
    assert prix_logos.type_image(PNG) == "image/png"
    assert prix_logos.type_image(b'<?xml version="1.0"?>\n<svg></svg>') == "image/svg+xml"
    assert prix_logos.type_image(b"<!doctype html><svg>") == ""


def test_lu_une_fois_puis_garde(tmp_path):
    dossier, vus = str(tmp_path / "logos"), []

    def page(url, _delai):
        vus.append(url)
        if "refus" in url:
            raise page_lecture.RefusSite(url, "non")
        if "coupe" in url:
            raise page_lecture.Erreur("site injoignable")
        return '<link rel="icon" href="/i.png">'

    def icone(url, _delai):
        if "coupe" in url:
            raise page_lecture.Erreur("site injoignable")
        return b"" if "sans" in url else PNG

    demande = {"adresses": ["https://www.a.example/produit/1", "https://refus.example",
                            "https://sans.example", "https://coupe.example", "http://x.example", 3]}
    r = prix_logos.logos(demande, dossier, page, icone)
    assert r["logos"] == {} and len(r["manquants"]) == 4 and vus == []

    r = prix_logos.logos({**demande, "lire": True}, dossier, page, icone)
    assert r["logos"]["a.example"].startswith("data:image/png;base64,")
    assert r["logos"]["refus.example"] == r["logos"]["sans.example"] == ""
    assert "coupe.example" not in r["logos"] and r["manquants"] == []
    assert "https://www.a.example" in vus

    # Rien n'est relu, sauf le site qui était coupé.
    vus.clear()
    prix_logos.logos({**demande, "lire": True}, dossier, page, icone)
    assert vus == ["https://coupe.example"]


def test_huit_sites_par_appel(tmp_path):
    adresses = [f"https://s{i}.example" for i in range(11)]
    r = prix_logos.logos({"adresses": adresses, "lire": True}, str(tmp_path),
                         lambda u, d: "", lambda u, d: PNG)
    assert len(r["logos"]) == 8 and r["manquants"] == adresses[8:]


def test_adresse_privee_refusee():
    for url in ("https://127.0.0.1/a.png", "http://a.example/a.png"):
        try:
            prix_logos.lire_image(url)
        except page_lecture.Erreur:
            continue
        raise AssertionError(url)
