import os, time
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright

_t = ThreadPoolExecutor(max_workers=1)
_page = None
_ctx = None
_pw = None   # pilote Playwright gardé : un 2e sync_playwright().start() dans le même thread échoue

def _page_morte(page):
    try:
        return page.is_closed()
    except Exception:      # contexte/navigateur fermé : la page est morte aussi
        return True

def _lancer():
    """(Re)lance le contexte persistant profil_agent et recrée la page."""
    global _page, _ctx, _pw
    profil = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profil_agent")
    if _pw is None:
        _pw = sync_playwright().start()
    try:
        _ctx = _pw.chromium.launch_persistent_context(profil, headless=False, slow_mo=800)
    except Exception:
        # Pilote mort : on l'arrête proprement et on repart une seule fois.
        try:
            _pw.stop()
        except Exception:
            pass
        _pw = sync_playwright().start()
        _ctx = _pw.chromium.launch_persistent_context(profil, headless=False, slow_mo=800)
    _page = _ctx.new_page()
    return _page

def _p():
    global _page, _ctx
    if _page is not None and not _page_morte(_page):
        return _page
    # Fenêtre fermée par l'utilisateur : si le contexte vit encore, une
    # nouvelle page suffit ; sinon on relance le contexte persistant.
    if _ctx is not None:
        try:
            _page = _ctx.new_page()
            return _page
        except Exception:  # contexte fermé aussi : relance complète ci-dessous
            _ctx = None
            _page = None
    return _lancer()

def _est_fermee(e):
    texte = f"{type(e).__name__} {e}".lower()
    return any(m in texte for m in (
        "targetclosed", "target page, context or browser has been closed",
        "target closed", "page closed", "browser has been closed",
        "context has been closed", "connection closed"))

def _run(f):
    global _page
    try:
        return _t.submit(f).result()
    except Exception as e:
        if not _est_fermee(e):
            raise
        # Page/cible fermée pendant l'action : on oublie la page morte et
        # on réessaie UNE fois (l'appel suivant recrée page/contexte).
        _page = None
        return _t.submit(f).result()

def ouvrir(url):
    return _run(lambda: (_p().goto(url), _p().title())[1])

def cliquer(texte):
    return _run(lambda: _p().get_by_text(texte).first.click())

def telecharger(texte):
    def f():
        with _p().expect_download() as d:
            _p().get_by_text(texte).first.click()
        nom = f"{int(time.time())}_{d.value.suggested_filename}"
        chemin = os.path.join(os.path.expanduser("~"), "Downloads", nom)
        d.value.save_as(chemin)
        return chemin
    return _run(f)
