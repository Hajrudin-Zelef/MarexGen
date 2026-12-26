"""Essai réel avec un vrai Chromium, sans internet : pages servies par
interception de route sur un hôte fictif public (le Chromium de la
machine de dev bloque 127.0.0.1 par ses contrôles réseau local, ce
que le Chrome de production ne fait pas pour un site public),
injection de test du constructeur (executable_path).
Sauté sauf si Playwright est installé ET
MAREXGEN_PAGE_TEST_CHROME désigne un exécutable Chromium/Chrome.
Exemple : MAREXGEN_PAGE_TEST_CHROME=/opt/meta-chromium/chrome
"""
import asyncio
import os
import sys

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

CHROME = os.environ.get("MAREXGEN_PAGE_TEST_CHROME", "")
pytest.importorskip("playwright")
if not CHROME or not os.path.exists(CHROME):
    pytest.skip("MAREXGEN_PAGE_TEST_CHROME non défini",
                allow_module_level=True)

import page_service as svc  # noqa: E402

PAGES = {
    "/": """<html><head><title>Accueil test</title></head><body>
      <h1>Bonjour</h1><a href="/formulaire">Formulaire</a>
      <a href="/redirige-prive">Interne</a></body></html>""",
    "/formulaire": """<html><head><title>Formulaire</title></head><body>
      <label>Nom <input name="nom" type="text"></label>
      <label>Secret <input name="secret" type="password"></label>
      <label>Carte <input name="carte" autocomplete="cc-number"></label>
      <button>Envoyer</button></body></html>""",
}




def arguments_test():
    # Flags propres à la machine de dev (politique Chromium locale) ;
    # jamais en production.
    brut = os.environ.get("MAREXGEN_PAGE_TEST_ARGS", "")
    return brut.split() if brut else []


def test_navigateur_reel(tmp_path):
    base = "https://exemple.test"
    navigateur = svc.NavigateurPlaywright(
        executable_test=CHROME, arguments_test=arguments_test())
    service = svc.ServicePage(
        "jeton", donnees=str(tmp_path), navigateur=navigateur,
        resolveur=lambda h: ["8.8.8.8"])
    navigateur.resolveur = lambda h: ["8.8.8.8"]

    async def servir(route):
        from urllib.parse import urlsplit
        chemin = urlsplit(route.request.url).path
        if urlsplit(route.request.url).hostname != "exemple.test":
            await route.fallback()      # vers l'interception sécurité
        elif chemin == "/redirige-prive":
            # Redirection immédiate vers une adresse privée
            # (route.fulfill ne suit pas les 302 : meta refresh).
            await route.fulfill(
                status=200, content_type="text/html",
                body='<meta http-equiv="refresh" '
                     'content="0;url=http://10.0.0.9/interne">')
        elif chemin in PAGES:
            await route.fulfill(status=200, content_type="text/html",
                                body=PAGES[chemin])
        else:
            await route.fulfill(status=404, body="absent")

    async def scenario():
        await navigateur._demarrer()
        # Enregistrée après celle de sécurité : essayée en premier,
        # fallback() rend la main à l'interception de sécurité.
        await navigateur._contexte.route("**/*", servir)
        resultat = await service._executer(
            "ouvrir", {"action": "ouvrir", "url": base + "/"})
        assert resultat["ok"], resultat["texte"]
        assert "Bonjour" in resultat["texte"]
        assert "[1] lien : Formulaire" in resultat["texte"]

        resultat = await service._executer(
            "cliquer", {"action": "cliquer", "cible": "Formulaire"})
        assert resultat["ok"], resultat["texte"]
        elements = {e["libelle"]: e for e in resultat["elements"]}
        nom = next(e for e in resultat["elements"]
                   if e.get("nom") == "nom")
        secret = next(e for e in resultat["elements"]
                      if e.get("type") == "password")
        carte = next(e for e in resultat["elements"]
                     if e.get("autocomplete") == "cc-number")
        assert elements  # extraction réelle non vide

        resultat = await service._executer("remplir", {
            "action": "remplir", "numero": nom["n"], "texte": "Essai"})
        assert resultat["ok"], resultat["texte"]
        for sensible in (secret, carte):
            resultat = await service._executer("remplir", {
                "action": "remplir", "numero": sensible["n"],
                "texte": "1234"})
            assert not resultat["ok"] and "refusé" in resultat["texte"]

        # Redirection vers une adresse privée : bloquée par
        # l'interception de requête, la page ne part pas là-bas.
        resultat = await service._executer(
            "ouvrir", {"action": "ouvrir", "url": base + "/redirige-prive"})
        await asyncio.sleep(1.5)
        assert navigateur.dernier_blocage is not None
        assert "10.0.0.9" in navigateur.dernier_blocage
        assert not navigateur.url_actuelle().startswith("http://10.")

        profil = navigateur._profil
        assert profil and os.path.isdir(profil)

    async def scenario_avec_fermeture():
        try:
            await scenario()
        finally:
            profil = navigateur._profil
            await navigateur.fermer()
            assert not profil or not os.path.exists(profil)

    asyncio.run(scenario_avec_fermeture())
