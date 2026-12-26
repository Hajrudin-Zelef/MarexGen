"""Browse-1 : vrai navigateur via le binaire `browse` (MCP + extension).

Contrats :
- `browse` absent → consigne de repli Playwright (navigateur.py / channel),
  jamais `browse navigate` (pas d'ordre voué à l'échec).
- `browse` présent + navigateur pairé → consigne CLI exacte (navigate,
  snapshot, click, handoff + Continue humain, allowedOrigins en garde-fou),
  jamais de résolution de captcha par SAM.
- Recherche web coupée → aucune consigne navigateur/Browse.
"""

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import bridge_browse


def test_browse_absent_repli_playwright_sans_ordre_browse():
    lignes = bridge_browse.consignes_browse(
        navigateur="chrome", web_defaut=True,
        browse={"installe": False, "relais": False, "navigateurs": []},
    )
    texte = "\n".join(lignes)
    assert "NAVIGATEUR" in texte
    assert "browse navigate" not in texte
    assert "navigateur.py" in texte or "channel=" in texte


def test_browse_paire_consignes_cli_exactes_et_handoff_humain():
    lignes = bridge_browse.consignes_browse(
        navigateur="chrome", web_defaut=True,
        browse={"installe": True, "relais": True, "navigateurs": ["chrome-perso"]},
    )
    texte = "\n".join(lignes)
    assert "browse navigate" in texte
    assert "browse status" in texte
    assert "browse snapshot" in texte
    assert "browse handoff" in texte
    assert "browse press PageDown" in texte
    # Vitesse : pas d'étape de vérification systématique, actions regroupées.
    assert "vérifie d'abord `browse status`" not in texte
    assert "UNE seule exécution" in texte
    assert "Continue" in texte
    assert "allowedOrigins" in texte
    assert "captcha" in texte.lower()


def test_web_coupee_aucune_consigne_navigateur():
    lignes = bridge_browse.consignes_browse(
        navigateur="chrome", web_defaut=False,
        browse={"installe": True, "relais": True, "navigateurs": ["chrome-perso"]},
    )
    assert lignes == []


def test_statut_browse_absent():
    statut = bridge_browse.statut_browse(lequel=lambda _: None)
    assert statut == {"installe": False, "relais": False, "navigateurs": []}


def test_statut_browse_present_relais_ferme():
    statut = bridge_browse.statut_browse(
        lequel=lambda _: "/usr/bin/browse",
        executer=lambda *a, **k: (_ for _ in ()).throw(OSError("pas de relay")),
    )
    assert statut["installe"] is True
    assert statut["relais"] is False


def test_l14d_page_sans_fenetre_browse_cas_seulement():
    installe = {"installe": True, "relais": True, "navigateurs": ["chrome-perso"]}
    texte = "\n".join(bridge_browse.consignes_browse(
        navigateur="chrome", web_defaut=True, browse=installe,
        page_sans_fenetre=True))
    assert "cas browse seulement" in texte
    assert "page publique à lire = page.py" in texte
    assert "browse navigate" in texte            # mécanique browse inchangée
    # Replis sans browse : plus d'ordre de chercher/lire en fenêtre visible.
    for navigateur in ("chrome", "chromium"):
        texte = "\n".join(bridge_browse.consignes_browse(
            navigateur=navigateur, web_defaut=True,
            browse={"installe": False, "relais": False, "navigateurs": []},
            page_sans_fenetre=True))
        assert "cas browse seulement" in texte, navigateur
        assert "pour les recherches, utilise navigateur.py" not in texte
        assert "voie la recherche" not in texte


def test_l14d_page_eteinte_consignes_browse_inchangees():
    for navigateur in ("chrome", "edge", "chromium"):
        for installe in (True, False):
            browse = {"installe": installe, "relais": installe, "navigateurs": []}
            assert bridge_browse.consignes_browse(
                navigateur=navigateur, web_defaut=True, browse=browse,
                page_sans_fenetre=False) == bridge_browse.consignes_browse(
                navigateur=navigateur, web_defaut=True, browse=browse)
