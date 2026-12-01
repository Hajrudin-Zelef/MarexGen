import os, time
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright

_t = ThreadPoolExecutor(max_workers=1)
_page = None

def _p():
    global _page
    if _page is None:
        pw = sync_playwright().start()
        profil = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profil_agent")
        ctx = pw.chromium.launch_persistent_context(profil, headless=False, slow_mo=800)
        _page = ctx.new_page()
    return _page

def _run(f):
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