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
    generer_pdf_html(markdown_vers_html(markdown), sortie)


def generer_pdf_html(page_html, sortie, marges_mm=16, pied=None,
                     format_papier="A4", paysage=False):
    """Lot 18-1 : PDF depuis un HTML déjà construit (documents.py), avec
    exactement les mêmes protections : aucun réseau, JavaScript coupé,
    30 s au plus, Chromium toujours refermé. `pied` : texte de pied de
    page à gauche, « Page x / y » à droite ; sans pied, numéros centrés."""
    debut = time.monotonic()

    def restant():
        return DELAI_TOTAL - (time.monotonic() - debut)

    if restant() <= 0:
        raise ErreurPDF("délai dépassé")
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
                options_lancement = {}
                # Surcharge de développement (Chromium système) ; en
                # production, le Chromium de Playwright est utilisé.
                chromium = os.environ.get("MAREXGEN_CHROMIUM", "").strip()
                if chromium:
                    options_lancement["executable_path"] = chromium
                    args = os.environ.get("MAREXGEN_CHROMIUM_ARGS", "").strip()
                    if args:
                        import shlex
                        options_lancement["args"] = shlex.split(args)
                navigateur = pw.chromium.launch(
                    headless=True, timeout=max(1000, int(min(10.0, restant()) * 1000)),
                    **options_lancement)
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
            if pied is False:
                pied_template = None
                marges = {"top": f"{marges_mm}mm",
                          "bottom": f"{marges_mm}mm",
                          "left": f"{marges_mm}mm",
                          "right": f"{marges_mm}mm"}
            elif pied is None:
                pied_template = (
                    '<div style="width:100%;text-align:center;font-size:9px;'
                    'color:#666;font-family:Arial,sans-serif;">'
                    '<span class="pageNumber"></span> / '
                    '<span class="totalPages"></span></div>')
                marges = {"top": "18mm", "bottom": "18mm",
                          "left": "16mm", "right": "16mm"}
            else:
                # Un e-mail ou un numéro n'est jamais coupé en fin de ligne.
                morceaux_pied = " · ".join(
                    m if len(m) > 60 else
                    f'<span style="white-space:nowrap;">{m}</span>'
                    for m in html.escape(pied).split(" · "))
                pied_template = (
                    '<div style="width:100%;font-size:10px;color:#66757d;'
                    'font-family:Arial,sans-serif;">'
                    f'<div style="margin:0 {marges_mm}mm;'
                    'border-top:0.6pt solid #8aa5ae;padding-top:5px;'
                    'display:flex;justify-content:space-between;gap:12px;">'
                    f'<span>{morceaux_pied}</span>'
                    '<span style="white-space:nowrap;">Page '
                    '<span class="pageNumber"></span> / '
                    '<span class="totalPages"></span></span></div></div>')
                marges = {"top": f"{marges_mm}mm",
                          "bottom": f"{marges_mm}mm",
                          "left": f"{marges_mm}mm",
                          "right": f"{marges_mm}mm"}
            page.pdf(
                path=sortie,
                format=format_papier if format_papier in ("A4", "A3")
                else "A4",
                landscape=bool(paysage),
                print_background=True,
                display_header_footer=pied_template is not None,
                header_template="<span></span>",
                footer_template=pied_template or "<span></span>",
                margin=marges,
                prefer_css_page_size=pied is False,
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
    parseur.add_argument("--html", action="store_true",
                         help="stdin = HTML déjà construit (documents.py)")
    parseur.add_argument("--marge", type=float, default=15)
    parseur.add_argument("--pied", default="")
    parseur.add_argument("--paysage", action="store_true",
                         help="page A4 paysage (planning annuel)")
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
        contenu = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        if args.html:
            generer_pdf_html(contenu, sortie, marges_mm=args.marge,
                             pied=args.pied, paysage=args.paysage)
        else:
            generer_pdf(contenu, sortie)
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
