"""Tests de la relance du navigateur (navigateur.py) — Playwright factice,
aucun vrai Chromium : page/contexte fermés simulés."""

import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))


class PageFactice:
    def __init__(self, contexte):
        self.contexte = contexte
        self.fermee = False
        self.url = None

    def is_closed(self):
        return self.fermee or self.contexte.ferme

    def goto(self, url):
        if self.is_closed():
            raise Exception("Target page, context or browser has been closed")
        self.url = url

    def title(self):
        if self.is_closed():
            raise Exception("Target page, context or browser has been closed")
        return f"Titre {self.url}"


class ContexteFactice:
    def __init__(self):
        self.ferme = False
        self.pages_creees = []

    def new_page(self):
        if self.ferme:
            raise Exception("Target page, context or browser has been closed")
        page = PageFactice(self)
        self.pages_creees.append(page)
        return page


class ChromiumFactice:
    def __init__(self, journal):
        self.journal = journal

    def launch_persistent_context(self, profil, headless, slow_mo):
        self.journal.append((profil, headless, slow_mo))
        return ContexteFactice()


@pytest.fixture
def navigateur(monkeypatch):
    """Module navigateur avec un Playwright factice injecté avant import."""
    journal = []

    demarrages = []

    class PlaywrightFactice:
        chromium = ChromiumFactice(journal)

        def start(self):
            # Comme le vrai : un 2e start() sans stop() dans le même thread échoue.
            if any(d is not None for d in demarrages):
                raise Exception("Sync API inside the asyncio loop")
            demarrages.append(self)
            return self

        def stop(self):
            demarrages[demarrages.index(self)] = None

    faux = types.ModuleType("playwright.sync_api")
    faux.sync_playwright = lambda: PlaywrightFactice()
    paquet = types.ModuleType("playwright")
    paquet.sync_api = faux
    monkeypatch.setitem(sys.modules, "playwright", paquet)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", faux)
    monkeypatch.delitem(sys.modules, "navigateur", raising=False)
    import navigateur as module
    module.journal_lancements = journal
    module.demarrages_pilote = demarrages
    yield module
    monkeypatch.delitem(sys.modules, "navigateur", raising=False)


def test_page_fermee_recreee_appel_suivant_reussit(navigateur):
    """Fenêtre fermée : l'appel suivant recrée la page (contexte encore
    vivant) et réussit, sans relancer le contexte persistant."""
    assert navigateur.ouvrir("https://exemple.test/1") == "Titre https://exemple.test/1"
    assert len(navigateur.journal_lancements) == 1
    profil, headless, slow_mo = navigateur.journal_lancements[0]
    assert profil.endswith("profil_agent")
    assert headless is False and slow_mo == 800

    navigateur._page.fermee = True  # l'utilisateur ferme la fenêtre
    assert navigateur.ouvrir("https://exemple.test/2") == "Titre https://exemple.test/2"
    assert len(navigateur.journal_lancements) == 1  # contexte réutilisé
    assert len(navigateur._ctx.pages_creees) == 2    # page recréée


def test_contexte_ferme_relance_complete(navigateur):
    """Contexte fermé aussi : le contexte persistant est relancé."""
    navigateur.ouvrir("https://exemple.test/1")
    navigateur._ctx.ferme = True

    assert navigateur.ouvrir("https://exemple.test/2") == "Titre https://exemple.test/2"
    assert len(navigateur.journal_lancements) == 2  # relance complète
    assert len(navigateur.demarrages_pilote) == 1   # pilote Playwright réutilisé


def test_erreur_page_fermee_pendant_action_reessaie_une_fois(navigateur):
    """Erreur de cible fermée pendant l'action : _page remis à None et
    un seul réessai, qui réussit sur la page recréée."""
    navigateur.ouvrir("https://exemple.test/1")
    appels = []

    def action():
        appels.append(1)
        if len(appels) == 1:
            raise Exception("Target closed")
        return navigateur._p().title()

    assert navigateur._run(action) == "Titre None"
    assert len(appels) == 2


def test_autre_erreur_pas_de_reessai(navigateur):
    """Une erreur qui n'est pas une fermeture remonte sans réessai."""
    appels = []

    def action():
        appels.append(1)
        raise ValueError("autre problème")

    with pytest.raises(ValueError):
        navigateur._run(action)
    assert len(appels) == 1
