import os
import sys

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

import page_securite as secu


@pytest.mark.parametrize("ip", [
    "10.0.0.5", "172.16.0.1", "172.31.255.1", "192.168.1.1",
    "127.0.0.1", "127.5.0.1", "169.254.1.1", "0.0.0.0", "0.1.2.3",
    "100.64.0.1", "100.127.0.1",
    "::1", "fc00::1", "fd12::1", "fe80::1", "64:ff9b::a00:1",
    "64:ff9b:1::1", "2002:0a00:0001::1", "::", "::127.0.0.1",
    "::ffff:10.0.0.1", "::ffff:127.0.0.1", "pas-une-ip",
])
def test_ip_privees_refusees(ip):
    assert secu.ip_privee(ip)


@pytest.mark.parametrize("ip", [
    "8.8.8.8", "1.1.1.1", "172.15.0.1", "172.32.0.1", "100.63.0.1",
    "100.128.0.1", "192.169.0.1", "2606:4700:4700::1111",
    "::ffff:8.8.8.8",
])
def test_ip_publiques_acceptees(ip):
    assert not secu.ip_privee(ip)


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://exemple.com/", "javascript:alert(1)",
    "chrome://settings", "data:text/html,x", "exemple.com",
    "https://user:pass@exemple.com/", "https://", "",
])
def test_url_schemes_refuses(url):
    with pytest.raises(secu.ErreurPage):
        secu.valider_url(url, resolveur=lambda h: ["8.8.8.8"])


def test_url_ip_privee_directe():
    with pytest.raises(secu.ErreurPage, match="privée"):
        secu.valider_url("http://192.168.0.10/admin")
    with pytest.raises(secu.ErreurPage, match="privée"):
        secu.valider_url("http://[::1]/")


def test_url_nom_vers_prive_refuse():
    # Une seule adresse privée parmi les réponses suffit (rebinding).
    with pytest.raises(secu.ErreurPage, match="privée"):
        secu.valider_url("https://exemple.com/",
                         resolveur=lambda h: ["8.8.8.8", "10.0.0.1"])


def test_url_publique_ok_et_localhost_refuse():
    assert secu.valider_url("https://exemple.com/a",
                            resolveur=lambda h: ["8.8.8.8"])
    for url in ("http://localhost:8080/", "http://x.local/",
                "http://nas.internal/"):
        with pytest.raises(secu.ErreurPage):
            secu.valider_url(url, resolveur=lambda h: ["8.8.8.8"])


def test_injection_test_boucle_seulement():
    assert secu.valider_url("http://127.0.0.1:9999/",
                            autoriser_local_test=True)
    with pytest.raises(secu.ErreurPage):
        secu.valider_url("http://192.168.1.1/",
                         autoriser_local_test=True)


def test_ressources():
    assert secu.url_ressource_autorisee("data:image/png;base64,x")
    assert secu.url_ressource_autorisee("blob:https://exemple.com/x")
    assert not secu.url_ressource_autorisee("file:///etc/passwd")
    assert not secu.url_ressource_autorisee(
        "http://10.0.0.1/x", resolveur=lambda h: ["10.0.0.1"])
    assert secu.url_ressource_autorisee(
        "https://exemple.com/x.js", resolveur=lambda h: ["8.8.8.8"])


@pytest.mark.parametrize("type_champ,auto", [
    ("password", None), ("text", "cc-number"), ("text", "cc-csc"),
    ("text", "section-x cc-exp"), ("text", "current-password"),
    ("text", "one-time-code"),
])
def test_champs_sensibles(type_champ, auto):
    assert secu.champ_sensible(type_champ, auto)


@pytest.mark.parametrize("type_champ,auto", [
    ("text", None), ("email", "email"), ("search", "off"),
    ("tel", "tel"), ("text", "name"),
])
def test_champs_normaux(type_champ, auto):
    assert not secu.champ_sensible(type_champ, auto)


def test_refus_site():
    assert secu.refus_site(403, "", "")
    assert secu.refus_site(401, "", "")
    assert secu.refus_site(429, "", "")
    assert secu.refus_site(200, "Access Denied", "")
    assert secu.refus_site(200, "", "Please complete the captcha")
    assert secu.refus_site(200, "Exemple", "Bienvenue") is None
    assert secu.refus_site(None, "Exemple", "Bienvenue") is None


@pytest.mark.parametrize("origine", [
    None, "", "http://localhost:5173", "http://127.0.0.1:8080",
    "https://[::1]", "wails://wails", "http://wails.localhost",
])
def test_origines_acceptees(origine):
    assert secu.origine_autorisee(origine)


@pytest.mark.parametrize("origine", [
    "https://exemple.com", "http://localhost.exemple.com",
    "null", "file://", "https://127.0.0.1.exemple.com",
])
def test_origines_refusees(origine):
    assert not secu.origine_autorisee(origine)
