"""Lot 19-52 : une valeur sans preuve ne passe jamais pour sûre."""
import os
import sys
from decimal import Decimal

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import agents_outils as outils  # noqa: E402
import energie  # noqa: E402
import preuves  # noqa: E402

DEMANDE = ("trouve le prix d'un onduleur 10 kVA online, et calcule l'autonomie "
           "pour une charge de 8 kW pendant 30 minutes")
LU = ["SRTG10KXLI 3 353 000 CFA 10000 VA / 10000 W Battery voltage +/- 96 V",
      "SRVS10KI 3,108.00 € HT 10 000 VA"]


def test_la_reponse_du_2_janvier_aurait_ete_arretee():
    reponse = ("Entre 1,55 et 4,82 M XOF HT, il faut 8 batteries 12 V "
               "(bus 48 V).\nSRVS10KI : 3 108 €, environ 2 038 900 XOF. "
               "SRTG10KXLI : 3 353 000 CFA. Modèle SRTX99KI.\n"
               "8 000 W × 0,5 h = 4 000 Wh. 4 000 / 0,72 ≈ 5 556 Wh.")
    assert preuves.ecarts(reponse, [DEMANDE] + LU) == [
        "4,82 M XOF", "8 batteries", "48 V", "SRTX99KI"]


@pytest.mark.parametrize("texte", [
    "Batteries : 192 V, 10 kVA",                    # ±96 V lu
    "Tension 48 V (hypothèse)",                     # dit franchement
    "```\nset voltage 48 V\n```",                   # commande
    "Secteur 230 V, batterie 12 V",
    "CHOIX : Et en 48 V ? | Autre",
    "Norme ISO27001, SHA-256, RAID10",
])
def test_pas_de_fausse_alerte(texte):
    assert preuves.ecarts(texte, [DEMANDE] + LU) == []


def test_sortie_de_calcul_sans_unite_connue():
    assert preuves.ecarts("Courant : 185,2 A", ["185.19"]) == []
    assert preuves.ecarts("Prix : 450 000 FCFA", ["Prix (FCFA) ; 450000"]) == []


def test_valeur_douteuse_d_un_agent_reste_signalee():
    assert preuves.ecarts("Bus 48 V", ["résumé : bus 48 V"],
                          douteux=["48 V"]) == ["48 V"]


def test_suppositions_de_sam():
    assert preuves.suppositions("8 kW, bus 48 V, rendement 0,9", DEMANDE) == ["48 V"]


def test_extraits_autour_des_valeurs():
    lu = "x " * 2000 + "Tension : 192 V nominal" + " y" * 2000
    extrait = preuves.extraits(["bus 192 V"], [lu])
    assert "192 V nominal" in extrait and len(extrait) < 500


def test_batteries_calculees_par_l_appli():
    texte = energie.batteries(8000, 30, 192)
    assert "16 batteries par branche" in texte and "TOTAL : 16" in texte
    sans = energie.batteries(8000, 30)
    assert "IMPOSSIBLE" in sans and "TOTAL" not in sans
    for args in ((8000, 2, 192), (8000, 30, 50), (-1, 30, 192), ("8", 30)):
        with pytest.raises(ValueError):
            energie.batteries(*args)


def test_part_rendue_croissante():
    parts = [energie.part_rendue(d) for d in (5, 10, 20, 30, 45, 90, 240, 600, 900)]
    assert parts == sorted(parts) and parts[-1] == 1


def test_outil_batteries_refuse_une_tension_inventee():
    c = outils.ContexteOutils("energie", ("internet",))
    c.demande = DEMANDE
    demande = {"puissance_w": 8000, "duree_min": 30, "tension_v": 48}
    assert "Refusé" in outils.executer(c, "calcul_batteries", demande)["texte"]
    assert c.lu == []
    c.lu.append(LU[0])
    demande["tension_v"] = 192
    assert "TOTAL : 16" in outils.executer(c, "calcul_batteries", demande)["texte"]
    assert preuves.tension_lue(Decimal(192), LU)


def test_reference_contredit_la_puissance():
    texte = ("Eaton 9E10KI — 10 kVA / 8 kW : 1 856 693 FCFA\n"
             "Schneider SRVS10KI — 10 kVA / 10 kW\n"
             "APC Easy UPS SRV6KI — 10 kVA / 10 kW : 2 838 746 FCFA\n"
             "SRTG10KXLI, 10 000 VA ; E3SUPS10KH 10 kVA ; câble RJ45, 6 kVA")
    assert preuves.incoherences(texte) == [
        "SRV6KI annoncé à 10 kVA (référence : 6 kVA)"]
    assert preuves.incoherences("Onduleur 10 kVA (SRV6KI)")
    assert not preuves.incoherences("Le SRV6KI ne fait que 6 kVA, il te faut 10 kVA")
    carte = ':::carte {"titre":"APC SRV6KI","valeur":"1 €","details":["10 kVA"]} :::'
    assert preuves.incoherences(carte)


def test_batteries_internes_trop_petites_pour_l_autonomie():
    dit = "L'Eaton 9E10KI (20 blocs 12 V / 9 Ah) est le moins cher."
    attendu = ["20 × 12 V 9 Ah = 2 160 Wh pour 4 000 Wh demandés"]
    assert preuves.incoherences(dit, DEMANDE) == attendu
    # Lu par un agent, oublié par SAM.
    assert preuves.incoherences("L'Eaton 9E10KI est le moins cher.", DEMANDE,
                                ["9E10KI : 20 × 12 V 9 Ah"]) == attendu
    for franc in (dit + " Il faut un pack externe.", "16 batteries 12 V 100 Ah"):
        assert preuves.incoherences(franc, DEMANDE) == []
    assert preuves.incoherences(dit, "prix d'un onduleur 10 kVA") == []
    assert all(preuves.est_incoherence(v) for v in attendu)


def test_deuxieme_essai_du_2_janvier():
    """Le reste de cette réponse était juste : aucune autre alerte."""
    demande = DEMANDE
    lu = ["Eaton 9E10KI 10000VA 8000W 2 830,51 € HT 20 x 12V 9Ah 240 V",
          "SRVS10KI 10 kVA 10 kW 3 108,30 € HT", "SRV6KI 4 327,64 € 10 kVA 10 kW",
          "rendement 0,949 Easy UPS 3S"]
    reponse = ("4 000 Wh utiles. L'Eaton 9E10KI : 1 856 693 FCFA HT "
               "(2 830,51 € HT).\n8 000 W × 0,5 h = 4 000 Wh.\n"
               "4 167 Wh avec un rendement de 0,96 (hypothèse)\n"
               "L'Eaton est donné avec 20 blocs 12 V / 9 Ah (240 V).\n"
               "SRVS10KI — 10 kVA / 10 kW : 2 038 911 FCFA HT\n"
               "SRV6KI — 10 kVA / 10 kW : 2 838 746 FCFA HT")
    assert preuves.ecarts(reponse, [demande] + lu) == []
    assert len(preuves.incoherences(reponse, demande)) == 2
