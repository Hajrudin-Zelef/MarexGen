"""Images produit (lot 14, sorti de la consigne) : lance browse execute
une seule fois pour tous les produits et affiche « produit → url ou (aucune) ».

    python images.py '[{"nom": "...", "url_fiche": "https://..."}]'
"""
import json
import sys

import browse_appel
import outils

# browse snapshot ne montre pas les meta og:image ; ce script lit le DOM
# via page.evaluate. __PRODUITS__ est remplacé par la liste JSON (une fois).
JS_IMAGES = """
const PRODUITS = __PRODUITS__;
const resultats = {};
const debut = Date.now();
const reste = () => 38000 - (Date.now() - debut);  // sous --timeoutMs 45000 : garder les images déjà trouvées
try {
  for (const p of PRODUITS) {
    let image = "";
    try {
      if (p.url_fiche && reste() > 5000) {
        await page.goto(p.url_fiche, { waitUntil: "domcontentloaded", timeout: Math.min(12000, reste()) });
        image = await page.evaluate(() => {
          const meta = document.querySelector('meta[property="og:image"]')
            || document.querySelector('meta[name="twitter:image"]');
          const brut = meta ? (meta.getAttribute("content") || "") : "";
          if (!brut) return "";
          try { return new URL(brut, location.href).href; } catch (e) { return ""; }
        });
      }
      if (!image && reste() > 5000) {
        await page.goto(
          "https://www.google.com/search?tbm=isch&q=" + encodeURIComponent(p.nom),
          { waitUntil: "domcontentloaded", timeout: Math.min(12000, reste()) });
        image = await page.evaluate(() => {
          const img = Array.from(document.images).find(
            (i) => (i.src || "").startsWith("https://encrypted-tbn"));
          return img ? img.src : "";
        });
      }
    } catch (e) {
      image = "";  // erreur ou défi anti-robot : produit suivant, pas de nouvel essai
    }
    resultats[p.nom] = image && image.startsWith("https://") ? image : "";
  }
} finally {
  try { await page.close(); } catch (e) {}
}
return JSON.stringify(resultats);
""".strip()


def preparer_script_images(produits):
    """JS_IMAGES avec la liste produits injectée en JSON (remplacement unique)."""
    assert JS_IMAGES.count("__PRODUITS__") == 1
    return JS_IMAGES.replace(
        "__PRODUITS__", json.dumps(produits, ensure_ascii=False), 1)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        produits = json.loads(argv[0]) if argv else []
    except Exception:
        produits = []
    if not isinstance(produits, list) or not produits:
        return 0
    script = preparer_script_images(produits)
    resultats = {}
    try:
        # Lot 19-2 : PATH d'abord, puis état partagé / dossiers Outils.
        # Lot 19-4 : sortie en fichier provisoire (browse_appel), sinon
        # le relais démarré au premier appel garde le tuyau ouvert.
        sortie = browse_appel.lancer(
            [outils.chemin("browse") or "browse", "execute", "--file", "-", "--timeoutMs", "45000"],
            60, entree=script.encode("utf-8"))
        for ligne in reversed(sortie.stdout.decode(
                "utf-8", errors="replace").splitlines()):
            if ligne.strip().startswith("{"):
                resultats = json.loads(ligne)
                break
    except Exception:
        resultats = {}
    for p in produits:
        nom = str(p.get("nom") or "") if isinstance(p, dict) else ""
        url = resultats.get(nom, "") if isinstance(resultats, dict) else ""
        if not (isinstance(url, str) and url.startswith("https://")):
            url = ""
        print(f"{nom} → {url or '(aucune)'}")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
