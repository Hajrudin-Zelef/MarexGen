"""Lot 14j-2 : Markdown → PDF propre avec le Chromium de Playwright.

Appelé par src/fichiers.py dans un processus séparé (sans console sous
Windows), stdin = Markdown, argument = chemin de sortie PDF temporaire.
Aucune requête réseau (http/https/file), JavaScript désactivé, HTML brut
désactivé, images remplacées par leur texte alternatif, 30 s au total et
Chromium toujours refermé.
"""

import argparse
import html
import os
import sys
import threading
import time

DELAI_TOTAL = 30.0


class ErreurPDF(Exception):
    """Erreur courte destinée à l'utilisateur (jamais de traceback)."""


def markdown_vers_html(markdown):
    """Markdown → HTML A4. html=False : le HTML brut est échappé ; images
    remplacées par leur texte alternatif (aucune image dans ce lot)."""
    try:
        from markdown_it import MarkdownIt
    except Exception as e:  # ImportError ou dépendance cassée
        raise ErreurPDF("markdown-it-py absent") from e
    md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False})
    try:
        md.enable("table")
    except Exception:
        pass

    def image_alt(_rendu, tokens, idx, options, env):
        alt = tokens[idx].content or tokens[idx].info or ""
        return html.escape(alt or "")

    md.add_render_rule("image", image_alt)
    corps = md.render(markdown)
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Document</title>
<style>
@page {{ size: A4; margin: 18mm 16mm 18mm 16mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt;
       line-height: 1.45; color: #1c1c22; margin: 0; }}
h1 {{ font-size: 20pt; margin: 0 0 10pt; }} h2 {{ font-size: 15pt; margin: 14pt 0 7pt; }}
h3 {{ font-size: 12.5pt; margin: 12pt 0 6pt; }}
p {{ margin: 0 0 7pt; overflow-wrap: anywhere; }}
ul, ol {{ margin: 0 0 8pt 18pt; padding: 0; }}
li {{ margin: 0 0 3pt; }}
h1, h2, h3, h4 {{ break-after: avoid; }} tr {{ break-inside: avoid; }}
table {{ width: 100%; border-collapse: collapse; margin: 8pt 0 10pt; }}
th, td {{ border: 1px solid #b9bcc7; padding: 4pt 6pt; text-align: left; vertical-align: top;
          overflow-wrap: anywhere; }}
th {{ background: #eef0f5; font-weight: 700; }}
pre {{ background: #f3f4f8; border: 1px solid #d7dae3; border-radius: 4pt; padding: 7pt;
       white-space: pre-wrap; overflow-wrap: anywhere; font-family: Consolas, "Courier New", monospace;
       font-size: 9pt; }}
code {{ font-family: Consolas, "Courier New", monospace; font-size: 9.3pt; }}
blockquote {{ margin: 6pt 0; padding-left: 9pt; border-left: 3px solid #c5c8d4; color: #4b4d5c; }}
a {{ color: #1f4fa3; text-decoration: none; }}
hr {{ border: none; border-top: 1px solid #cfd2dc; margin: 10pt 0; }}
img {{ display: none; }}
</style></head><body>{corps}</body></html>"""


def generer_pdf(markdown, sortie):
    """Génère le PDF à `sortie`. Lève ErreurPDF (message court). 30 s max,
    navigateur toujours fermé."""
    debut = time.monotonic()

    def restant():
        return DELAI_TOTAL - (time.monotonic() - debut)

    if restant() <= 0:
        raise ErreurPDF("délai dépassé")
    page_html = markdown_vers_html(markdown)
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        raise ErreurPDF("Chromium absent (Playwright indisponible)") from e

    navigateur = None
    pw = None
    try:
        with sync_playwright() as pw:
            if restant() <= 0:
                raise ErreurPDF("délai dépassé")
            try:
                navigateur = pw.chromium.launch(
                    headless=True, timeout=max(1000, int(min(10.0, restant()) * 1000)))
            except Exception as e:
                raise ErreurPDF("Chromium absent ou lancement impossible") from e
            contexte = navigateur.new_context(
                java_script_enabled=False, offline=True,
                viewport={"width": 794, "height": 1123})
            # Toutes les requêtes sont bloquées (http, https, file…).
            contexte.route("**/*", lambda route: route.abort())
            page = contexte.new_page()
            page.set_default_timeout(max(1000, int(min(8.0, restant()) * 1000)))
            page.set_content(page_html, wait_until="load",
                             timeout=max(1000, int(min(8.0, restant()) * 1000)))
            if restant() <= 2:
                raise ErreurPDF("délai dépassé")
            page.pdf(
                path=sortie, format="A4", print_background=True,
                display_header_footer=True,
                header_template="<span></span>",
                footer_template=(
                    '<div style="width:100%;text-align:center;font-size:9px;'
                    'color:#666;font-family:Arial,sans-serif;">'
                    '<span class="pageNumber"></span> / <span class="totalPages"></span></div>'),
                margin={"top": "18mm", "bottom": "18mm", "left": "16mm", "right": "16mm"},
            )
    except ErreurPDF:
        raise
    except Exception as e:
        nom = type(e).__name__
        if "Timeout" in nom or "timeout" in str(e).lower():
            raise ErreurPDF("délai dépassé") from e
        premiere = (str(e).strip().splitlines() or [""])[0][:80]
        raise ErreurPDF(f"échec de génération ({nom} {premiere})".replace(" )", ")")) from e
    finally:
        if navigateur is not None:
            try:
                navigateur.close()
            except Exception:
                pass
    if restant() < 0:
        try:
            os.remove(sortie)
        except OSError:
            pass
        raise ErreurPDF("délai dépassé")


def main(argv=None):
    parseur = argparse.ArgumentParser(prog="pdf.py")
    parseur.add_argument("sortie", nargs="?")
    parseur.add_argument("--sortie", dest="sortie_opt")
    try:
        args = parseur.parse_args(argv)
    except SystemExit:
        return 2
    sortie = args.sortie_opt or args.sortie
    if not sortie:
        print("PDF impossible : chemin de sortie manquant")
        return 2
    # page.pdf n'accepte pas de délai : ce minuteur coupe le processus, et le
    # pilote Playwright referme Chromium dès que son tube est coupé.
    def couper():
        print("PDF impossible : délai dépassé", flush=True)
        os._exit(1)
    garde = threading.Timer(DELAI_TOTAL, couper)
    garde.daemon = True
    garde.start()
    try:
        markdown = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        generer_pdf(markdown, sortie)
        return 0
    except ErreurPDF as e:
        print(f"PDF impossible : {e}")
        return 1
    except Exception as e:
        print(f"PDF impossible : erreur ({type(e).__name__})")
        return 1
    finally:
        garde.cancel()


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
