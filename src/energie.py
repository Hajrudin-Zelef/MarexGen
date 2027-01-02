"""Lot 19-52 : le parc de batteries calculé par l'application, pas par l'IA.

La tension vient de la fiche de l'onduleur : sans elle, le nombre de
batteries n'est pas calculé. Une décharge rapide rend bien moins que la
capacité écrite sur la batterie : table prudente pour le plomb étanche
(C10, fin vers 1,70 V par élément). Le tableau du fabricant fait foi.
"""

import math

# durée (min) -> part de la capacité C10 rendue
_DECHARGE = ((5, .22), (10, .30), (15, .38), (30, .50), (60, .60),
             (120, .70), (180, .77), (300, .86), (600, 1.0))
VIEILLISSEMENT = 1.25       # batterie à remplacer quand elle tombe à 80 %


def part_rendue(duree_min):
    if duree_min >= 600:
        return 1.0
    for (d1, p1), (d2, p2) in zip(_DECHARGE, _DECHARGE[1:]):
        if d1 <= duree_min <= d2:
            return p1 + (p2 - p1) * (duree_min - d1) / (d2 - d1)
    raise ValueError("durée de 5 minutes au moins : en dessous, seul le "
                     "tableau du fabricant est fiable")


def _nombre(valeur, nom, mini, maxi):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) \
            or not mini <= valeur <= maxi:
        raise ValueError(f"{nom} : nombre entre {mini} et {maxi}")
    return float(valeur)


def _fr(valeur, decimales=0):
    return f"{valeur:,.{decimales}f}".replace(",", " ").replace(".", ",")


def batteries(puissance_w, duree_min, tension_v=None, capacite_ah=100,
              rendement=0.9, bloc_v=12):
    """Texte prêt à citer, hypothèses comprises. ValueError = phrase."""
    p = _nombre(puissance_w, "puissance en watts", 1, 10_000_000)
    d = _nombre(duree_min, "durée en minutes", 1, 6000)
    r = _nombre(rendement, "rendement", 0.5, 1)
    c = _nombre(capacite_ah, "capacité en Ah", 1, 5000)
    b = _nombre(bloc_v, "tension d'un bloc", 2, 12)
    cote = p / r
    lignes = [
        f"Énergie utile : {_fr(p)} W × {_fr(d / 60, 2)} h = {_fr(p * d / 60)} Wh.",
        f"Puissance côté batteries : {_fr(p)} / {_fr(r, 2)} = {_fr(cote)} W "
        f"(rendement {_fr(r, 2)} : hypothèse, sauf s'il vient de la fiche)."]
    if tension_v is None:
        lignes.append("Nombre de batteries : IMPOSSIBLE sans la tension "
                      "batteries de l'onduleur. Ne donne aucun nombre : dis "
                      "qu'il faut la fiche du modèle exact.")
        return "\n".join(lignes)
    u = _nombre(tension_v, "tension des batteries", 2, 1000)
    serie = u / b
    if abs(serie - round(serie)) > 1e-6:
        raise ValueError(f"{_fr(u)} V n'est pas un multiple de {_fr(b)} V")
    serie, part = round(serie), part_rendue(d)
    courant = cote / u
    besoin = courant * d / 60 / part * VIEILLISSEMENT
    branches = max(1, math.ceil(besoin / c - 1e-9))
    lignes += [
        f"Courant de décharge : {_fr(cote)} / {_fr(u)} = {_fr(courant, 1)} A.",
        f"En série : {_fr(u)} / {_fr(b)} = {serie} batteries par branche.",
        f"Capacité nécessaire : {_fr(courant, 1)} A × {_fr(d / 60, 2)} h / "
        f"{_fr(part, 2)} × {_fr(VIEILLISSEMENT, 2)} = {_fr(besoin, 1)} Ah.",
        f"Branches de {_fr(c)} Ah : {branches}. TOTAL : {serie * branches} "
        f"batteries de {_fr(b)} V {_fr(c)} Ah.",
        f"Hypothèses : en {_fr(d)} min une batterie plomb rend environ "
        f"{_fr(part * 100)} % de sa capacité, et 25 % de marge pour le "
        "vieillissement. Le tableau d'autonomie du fabricant fait foi."]
    return "\n".join(lignes)
