"""Tests du store de paramètres du pont (``src/bridge_settings.py``).

Validation type Cetas Lite : clés inconnues ignorées, valeurs hors liste
ramenées au défaut, fichier absent/corrompu → défauts, écriture atomique.
"""

import json
import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

from bridge_fournisseurs import fournisseurs_defaut  # noqa: E402
import bridge_alias  # noqa: E402
from bridge_settings import (  # noqa: E402
    CLES,
    Parametres,
    parametres_defaut,
    valider_parametres,
)


def store(tmp_path):
    return Parametres(str(tmp_path / "parametres.json"))


# ── chargement ───────────────────────────────────────────────────────────────


def test_fichier_absent_rend_les_defauts(tmp_path):
    assert store(tmp_path).charger() == parametres_defaut()
    assert not (tmp_path / "parametres.json").exists()  # charger n'écrit pas


def test_fichier_corrompu_rend_les_defauts(tmp_path):
    chemin = tmp_path / "parametres.json"
    chemin.write_text("{ pas du json", encoding="utf-8")

    assert store(tmp_path).charger() == parametres_defaut()


def test_fichier_non_objet_rend_les_defauts(tmp_path):
    chemin = tmp_path / "parametres.json"
    chemin.write_text("[1, 2, 3]", encoding="utf-8")

    assert store(tmp_path).charger() == parametres_defaut()


def test_cles_inconnues_sont_ignorees(tmp_path):
    chemin = tmp_path / "parametres.json"
    chemin.write_text(json.dumps({"theme": "sombre", "pirate": 1}), encoding="utf-8")

    valeurs = store(tmp_path).charger()

    assert valeurs["theme"] == "sombre"
    assert "pirate" not in valeurs
    assert set(valeurs) == set(CLES)


# ── validation ───────────────────────────────────────────────────────────────


def test_valeurs_hors_liste_retombent_sur_le_defaut():
    valeurs = valider_parametres(
        {
            "theme": "rose",
            "palette": "fluo",
            "mode_agent": "super",
            "permission": "root",
            "web_defaut": "oui",
        }
    )

    defauts = parametres_defaut()
    assert valeurs["theme"] == defauts["theme"]
    assert valeurs["palette"] == defauts["palette"]
    assert valeurs["mode_agent"] == defauts["mode_agent"]
    assert valeurs["permission"] == defauts["permission"]
    assert valeurs["web_defaut"] == defauts["web_defaut"]


def test_valeurs_valides_conservees():
    valeurs = valider_parametres(
        {
            "theme": "sombre",
            "palette": "violet",
            "mode_agent": "chat",
            "permission": "lecture",
            # Lot 19-5 : choix Plan fait après la migration unique, gardé.
            "auto_migration_faite": True,
            "web_defaut": False,
            "modele_prioritaire": "deepseek-chat",
        }
    )

    assert valeurs == {
        "samagent": bridge_alias.defaut(),
        "agents": {},   # lot 19-51 : changements seulement
        "theme": "sombre",
        "palette": "violet",
        "modele_prioritaire": "deepseek-chat",
        "web_defaut": False,
        "navigateur": "chromium",
        "prompt_compact": True,
        "mode_agent": "chat",
        "mode_audio": "dictee",
        "permission": "lecture",
        "skills_actifs": [],
        "resume_matin": True,
        "corpus_dossier": "",
        "executions_max": 150,  # lot 19-5
        "duree_max_tour": 7200,  # lot 19-5
        "lignes_apercu": 3,
        "moteurs": [
            {"nom": "nws", "actif": True, "url": "https://nws.neva-ci.pro"},
            {"nom": "tavily", "actif": False, "url": ""},
            {"nom": "exa", "actif": False, "url": ""},
            {"nom": "brave", "actif": False, "url": ""},
            {"nom": "you", "actif": False, "url": ""},
            {"nom": "parallel", "actif": False, "url": ""},
            {"nom": "oxylabs", "actif": False, "url": ""},
            {"nom": "searxng", "actif": False, "url": ""},
            {"nom": "jina", "actif": False, "url": ""}],
        "cache_actif": True,
        "cache_dossier": "",
        "choix_actifs": True,
        "prenom_accueil": "",
        "fond_halo": True,
        "navigateur_direct": True,
        "voix_nom": "",
        "voix_vitesse": 1.0,
        "voix_auto": False,
        "voix_continuer": True,
        "collectes_actives": True,
        "meta_ouverte": False,
        "raisonnement": {},
        "page_sans_fenetre": True,
        "relais_modele": "relais",
        "modele_documents": "",
            "office_fichier_ouvert": "demander",
            "filee_dossier": "",
            "filee_confirme": "",
        "fournisseurs": fournisseurs_defaut(),
        "recherche_spontanee": True,   # lot 19-5
        "classeur_actif": True,        # lot 19-20
        "auto_migration_faite": True,  # lot 19-5
    }


def test_skills_actifs_filtre_types_doublons_et_inconnus():
    valeurs = valider_parametres(
        {"skills_actifs": ["code-review", "code-review", 42, "", "inconnu"]},
        skills=["code-review", "tdd-workflow"],
    )

    assert valeurs["skills_actifs"] == ["code-review"]


def test_skills_actifs_sans_liste_blanche_garde_les_chaines():
    valeurs = valider_parametres({"skills_actifs": ["a", 1, "b"]})

    assert valeurs["skills_actifs"] == ["a", "b"]


def test_modele_prioritaire_verifie_les_slots_quand_fournis():
    assert valider_parametres(
        {"modele_prioritaire": "absent"}, labels_modeles=["a-mini"]
    )["modele_prioritaire"] == ""

    assert valider_parametres(
        {"modele_prioritaire": "a-mini"}, labels_modeles=["a-mini"]
    )["modele_prioritaire"] == "a-mini"


def test_modele_prioritaire_sans_slots_garde_la_chaine():
    # Avant authentification, les slots ne sont pas connus : on conserve la
    # valeur posée (elle a été validée à l'écriture quand les slots existaient).
    assert valider_parametres({"modele_prioritaire": "deepseek-chat"})[
        "modele_prioritaire"
    ] == "deepseek-chat"


# ── écriture ─────────────────────────────────────────────────────────────────


def test_ecrire_puis_charger_roundtrip(tmp_path):
    p = store(tmp_path)
    p.ecrire({"theme": "sombre", "palette": "vert", "web_defaut": False})

    assert p.charger()["theme"] == "sombre"
    assert p.charger()["palette"] == "vert"
    assert p.charger()["web_defaut"] is False
    # pas de fichier temporaire résiduel
    assert sorted(os.listdir(tmp_path)) == ["parametres.json"]


def test_definir_cle_inconnue_leve_une_erreur(tmp_path):
    p = store(tmp_path)
    try:
        p.definir("pirate", 1)
    except ValueError as e:
        assert "pirate" in str(e)
    else:  # pragma: no cover - échec explicite
        raise AssertionError("clé inconnue acceptée")


def test_definir_valide_et_persiste(tmp_path):
    p = store(tmp_path)
    p.ecrire({"theme": "sombre"})

    valeurs = p.definir("theme", "clair")

    assert valeurs["theme"] == "clair"
    assert Parametres(str(tmp_path / "parametres.json")).charger()["theme"] == "clair"


def test_definir_valeur_invalide_retombe_sur_le_defaut(tmp_path):
    p = store(tmp_path)
    p.ecrire({"theme": "sombre"})

    valeurs = p.definir("theme", "turquoise")

    assert valeurs["theme"] == "clair"  # défaut, pas l'ancienne valeur


def test_definir_skills_actifs_filtre_les_inconnus(tmp_path):
    p = store(tmp_path)

    valeurs = p.definir("skills_actifs", ["code-review", "inconnu"], skills=["code-review"])

    assert valeurs["skills_actifs"] == ["code-review"]


def test_fichier_ecrit_en_utf8_sans_ascii_escape(tmp_path):
    p = store(tmp_path)
    p.ecrire({"modele_prioritaire": "modèle-éà"})

    brut = (tmp_path / "parametres.json").read_text(encoding="utf-8")
    assert "modèle-éà" in brut


def test_fichier_non_utf8_rend_les_defauts(tmp_path):
    """Corruption binaire (disque/antivirus/édition) : UnicodeDecodeError est
    un ValueError, pas un JSONDecodeError — un charger qui ne l'attrape pas fait
    planter le pont AVANT l'authentification (crash-loop du superviseur)."""
    (tmp_path / "parametres.json").write_bytes(b"\xff\xfe\x00bad")

    assert store(tmp_path).charger() == parametres_defaut()


def test_charger_filtre_les_skills_disparus(tmp_path):
    """Un skill retiré du disque ne doit pas rester actif éternellement."""
    chemin = tmp_path / "parametres.json"
    chemin.write_text(json.dumps({"skills_actifs": ["encore-la", "parti"]}), encoding="utf-8")

    valeurs = store(tmp_path).charger(skills=["encore-la"])

    assert valeurs["skills_actifs"] == ["encore-la"]


def test_skills_noms_tronques_a_la_longueur_max():
    valeurs = valider_parametres({"skills_actifs": ["x" * 300]})

    assert valeurs["skills_actifs"] == ["x" * 120]


def test_definir_filtre_skills_meme_pour_une_autre_cle(tmp_path):
    """Une écriture de `theme` ne doit pas ressusciter un skill disparu."""
    chemin = tmp_path / "parametres.json"
    chemin.write_text(
        json.dumps({"skills_actifs": ["disparu", "encore-la"]}), encoding="utf-8"
    )
    p = store(tmp_path)

    p.definir("theme", "sombre", skills=["encore-la"])

    assert p.charger(skills=["encore-la"])["skills_actifs"] == ["encore-la"]
    assert json.loads(chemin.read_text(encoding="utf-8"))["skills_actifs"] == ["encore-la"]


def test_mode_audio_defaut_dictee():
    assert parametres_defaut()["mode_audio"] == "dictee"


def test_mode_audio_valide_conserve():
    assert valider_parametres({"mode_audio": "vocal"})["mode_audio"] == "vocal"


def test_mode_audio_hors_liste_retombe_sur_defaut():
    assert valider_parametres({"mode_audio": "cri"})["mode_audio"] == "dictee"


def test_l14b_migration_nws_vers_moteurs():
    """Première lecture : nws_actif/nws_url deviennent l'entrée nws ;
    ensuite une seule source de vérité (« moteurs »)."""
    v = valider_parametres({"nws_actif": False, "nws_url": "https://custom"})
    assert v["moteurs"][0] == {"nom": "nws", "actif": False,
                               "url": "https://custom"}
    assert len(v["moteurs"]) == 9 and v["moteurs"][1]["nom"] == "tavily"
    assert "nws_actif" not in v and "nws_url" not in v
    # déjà « moteurs » : ordre conservé, manquants complétés en ordre canonique
    v2 = valider_parametres({"moteurs": [
        {"nom": "tavily", "actif": True, "url": ""},
        {"nom": "nws", "actif": False, "url": ""}]})
    assert [m["nom"] for m in v2["moteurs"]][:2] == ["tavily", "nws"]
    assert len(v2["moteurs"]) == 9
    # valeur invalide → défauts
    v3 = valider_parametres({"moteurs": "non"})
    assert v3["moteurs"][0]["nom"] == "nws" and v3["moteurs"][0]["actif"]


def test_l14e_choix_actifs_defaut_valide_et_garde():
    assert valider_parametres({})["choix_actifs"] is True
    assert valider_parametres({"choix_actifs": False})["choix_actifs"] is False
    assert valider_parametres({"choix_actifs": "oui"})["choix_actifs"] is True


def test_l14f_prenom_accueil_et_fond_halo_valides():
    v = valider_parametres({})
    assert v["prenom_accueil"] == "" and v["fond_halo"] is True
    assert valider_parametres({"prenom_accueil": "  Awa "})["prenom_accueil"] == "Awa"
    assert valider_parametres({"prenom_accueil": ""})["prenom_accueil"] == ""
    assert len(valider_parametres({"prenom_accueil": "y" * 50})["prenom_accueil"]) == 30
    assert valider_parametres({"prenom_accueil": 42})["prenom_accueil"] == ""
    # Ancienne clé « prenom » (défaut « AncienPrenom ») : ignorée, jamais rétablie.
    assert "prenom" not in valider_parametres({"prenom": "AncienPrenom"})
    assert valider_parametres({"prenom": "AncienPrenom"})["prenom_accueil"] == ""
    assert valider_parametres({"fond_halo": False})["fond_halo"] is False
    assert valider_parametres({"fond_halo": "non"})["fond_halo"] is True


def test_l14c_navigateur_direct_defaut_valide_et_garde():
    assert "navigateur_direct" in CLES
    assert valider_parametres({})["navigateur_direct"] is True
    assert valider_parametres({"navigateur_direct": False})["navigateur_direct"] is False
    assert valider_parametres({"navigateur_direct": "non"})["navigateur_direct"] is True

def test_l14l_voix_reglages_defaut_validation_et_ancien_fichier(tmp_path):
    d = valider_parametres({})
    assert d["voix_nom"] == "" and d["voix_vitesse"] == 1.0 and d["voix_auto"] is False
    assert {"voix_nom", "voix_vitesse", "voix_auto"} <= set(CLES)
    v = valider_parametres({"voix_nom": "  Microsoft Hortense  ", "voix_vitesse": 1.25,
                            "voix_auto": True})
    assert v["voix_nom"] == "Microsoft Hortense"
    assert v["voix_vitesse"] == 1.25 and v["voix_auto"] is True
    assert len(valider_parametres({"voix_nom": "x" * 300})["voix_nom"]) == 200
    assert valider_parametres({"voix_nom": 42})["voix_nom"] == ""
    for brut, attendu in [(0.5, 0.7), (2.0, 1.5), (float("nan"), 1.0),
                          (float("inf"), 1.0), ("vite", 1.0), (True, 1.0)]:
        assert valider_parametres({"voix_vitesse": brut})["voix_vitesse"] == attendu, brut
    assert valider_parametres({"voix_auto": "oui"})["voix_auto"] is False
    # Ancien fichier sans clés voix : valable, défauts appliqués.
    chemin = tmp_path / "parametres.json"
    chemin.write_text(json.dumps({"theme": "sombre", "mode_audio": "vocal"}), encoding="utf-8")
    charge = store(tmp_path).charger()
    assert charge["theme"] == "sombre" and charge["voix_nom"] == ""
    assert charge["voix_vitesse"] == 1.0 and charge["voix_auto"] is False

def test_l14m_meta_ouverte_et_raisonnement_valides(tmp_path):
    d = valider_parametres({})
    assert d["meta_ouverte"] is False and d["raisonnement"] == {}
    assert valider_parametres({"meta_ouverte": True})["meta_ouverte"] is True
    assert valider_parametres({"meta_ouverte": "oui"})["meta_ouverte"] is False
    r = valider_parametres({"raisonnement": {
        "DeepSeek|deepseek-flash": False,
        "OpenRouter|deepseek/deepseek-v4.1-flash-1214": True,
        "mauvais": "non",
        "  ": True,
        3: True,
    }})
    assert r["raisonnement"] == {
        "DeepSeek|deepseek-flash": False,
        "OpenRouter|deepseek/deepseek-v4.1-flash-1214": True,
    }
    assert valider_parametres({"raisonnement": "oui"})["raisonnement"] == {}
    trop = {f"F|m{i}": bool(i % 2) for i in range(130)}
    assert len(valider_parametres({"raisonnement": trop})["raisonnement"]) == 100
    chemin = tmp_path / "parametres.json"
    chemin.write_text(json.dumps({"theme": "sombre"}), encoding="utf-8")
    charge = store(tmp_path).charger()
    assert charge["meta_ouverte"] is False and charge["raisonnement"] == {}


def test_l14d_page_sans_fenetre_defaut_valide_et_persiste(tmp_path):
    assert "page_sans_fenetre" in CLES
    assert valider_parametres({})["page_sans_fenetre"] is True
    assert valider_parametres({"page_sans_fenetre": False})["page_sans_fenetre"] is False
    assert valider_parametres({"page_sans_fenetre": "non"})["page_sans_fenetre"] is True
    # Ancien fichier sans la clé : défaut activé.
    chemin = tmp_path / "parametres.json"
    chemin.write_text(json.dumps({"theme": "sombre"}), encoding="utf-8")
    assert store(tmp_path).charger()["page_sans_fenetre"] is True
    # Éteint : persisté et relu.
    store(tmp_path).definir("page_sans_fenetre", False)
    assert store(tmp_path).charger()["page_sans_fenetre"] is False
