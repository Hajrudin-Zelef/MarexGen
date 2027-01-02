"""Lot 19-52 : une valeur sans preuve ne passe jamais pour sûre.

Fonctions pures. Elles comparent un texte (réponse de SAM, résumé d'agent)
avec ce qui a vraiment été lu : demande de l'utilisateur, pages, documents,
sorties d'outils. Contrôlé : prix, dates, grandeurs électriques, nombre de
batteries, références de produits. Dans le doute, rien n'est signalé : une
fausse alerte coûte un appel de plus et fatigue.
"""

import re
import unicodedata
from decimal import Decimal, InvalidOperation


def _sans_accents(texte):
    decompose = unicodedata.normalize(
        "NFKD", str(texte or "").replace("’", "'").lower())
    return "".join(c for c in decompose
                   if not unicodedata.combining(c))


_MONNAIES = {
    "fcfa": "XOF", "cfa": "XOF", "f cfa": "XOF", "xof": "XOF", "francs cfa": "XOF",
    "eur": "EUR", "€": "EUR", "euros": "EUR", "euro": "EUR",
    "usd": "USD", "$": "USD", "dollars": "USD", "dollar": "USD",
    "gbp": "GBP", "£": "GBP", "chf": "CHF",
}
_EUR_XOF = Decimal("655.957")
# Nombre français : 1 250 000 / 1.250.000 / 1250000 / 1 250,50.
# Espaces insécables comprises (\s les couvre en Unicode).
_RE_NOMBRE = (r"\d{1,3}(?:[ \u00a0\u202f.]\d{3})+(?:,\d{1,2})?"
              r"|\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?"     # 2,645.00 (pages anglaises)
              r"|\d+(?:[.,]\d{1,2})?")
_RE_MONTANT = re.compile(
    r"(?P<nombre>" + _RE_NOMBRE + r")"
    r"(?P<mult>\s*(?:millions?|milliards?|milliers?|(?-i:M))(?:\s+de)?)?"
    r"\s*(?P<monnaie>€|\$|£|(?:F?\s*CFA|XOF|francs?\s+CFA|EUR|euros?|"
    r"USD|dollars?|GBP|CHF)(?!\w))",
    re.IGNORECASE)
_RE_MONTANT_AVANT = re.compile(
    r"(?P<monnaie>€|\$|£)\s*(?P<nombre>" + _RE_NOMBRE + r")")
_MOIS_NUM = {nom: i + 1 for i, nom in enumerate((
    "janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet",
    "aout", "septembre", "octobre", "novembre", "decembre"))}
_RE_DATE_NUM = re.compile(
    r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b|\b(\d{4})-(\d{2})-(\d{2})\b")
_RE_DATE_TEXTE = re.compile(
    r"\b(\d{1,2})(?:er)?\s+(" + "|".join(_MOIS_NUM) + r")\s+(\d{4})\b")


def _valeur_nombre(texte):
    """« 1 250 000 » / « 1.250.000 » / « 1 250,50 » -> Decimal, ou None."""
    propre = re.sub(r"[\s\u00a0\u202f]", "", str(texte))
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", propre):
        propre = propre.replace(",", "")
    elif "," in propre:
        propre = propre.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", propre):
        propre = propre.replace(".", "")
    try:
        return Decimal(propre)
    except InvalidOperation:
        return None


def _montants(texte):
    """[(valeur Decimal, monnaie, texte affiché)] d'un texte."""
    trouves = []
    for m in _RE_MONTANT.finditer(str(texte or "")):
        valeur = _valeur_nombre(m.group("nombre"))
        if valeur is None:
            continue
        mult = _sans_accents(m.group("mult") or "")
        if "milliard" in mult:
            valeur *= Decimal(1_000_000_000)
        elif "million" in mult or mult.split()[:1] == ["m"]:
            valeur *= Decimal(1_000_000)
        elif "millier" in mult:
            valeur *= Decimal(1_000)
        monnaie = _MONNAIES.get(
            re.sub(r"\s+", " ", _sans_accents(m.group("monnaie"))).strip())
        if monnaie:
            trouves.append((valeur, monnaie, m.group(0).strip()))
    for m in _RE_MONTANT_AVANT.finditer(str(texte or "")):
        valeur = _valeur_nombre(m.group("nombre"))
        if valeur is not None:
            trouves.append((valeur, _MONNAIES[m.group("monnaie")],
                            m.group(0).strip()))
    return trouves


def _dates(texte):
    """[(aaaa-mm-jj, texte affiché)] ; dates impossibles ignorées."""
    trouves = []
    for m in _RE_DATE_NUM.finditer(str(texte or "")):
        if m.group(1):
            jour, mois, annee = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            annee, mois, jour = int(m.group(4)), int(m.group(5)), int(m.group(6))
        if 1 <= jour <= 31 and 1 <= mois <= 12:
            trouves.append((f"{annee:04d}-{mois:02d}-{jour:02d}",
                            m.group(0)))
    for m in _RE_DATE_TEXTE.finditer(_sans_accents(texte)):
        jour, mois, annee = int(m.group(1)), _MOIS_NUM[m.group(2)], int(m.group(3))
        if 1 <= jour <= 31:
            trouves.append((f"{annee:04d}-{mois:02d}-{jour:02d}",
                            m.group(0)))
    return trouves


# Grandeurs électriques : (facteur, unité de base). W et VA restent à part.
_UNITES = {"v": (1, "V"), "kv": (1000, "V"), "a": (1, "A"), "ah": (1, "Ah"),
           "w": (1, "W"), "kw": (1000, "W"), "mw": (10**6, "W"),
           "va": (1, "VA"), "kva": (1000, "VA"), "mva": (10**6, "VA"),
           "wh": (1, "Wh"), "kwh": (1000, "Wh"), "mwh": (10**6, "Wh")}
_RE_TECHNIQUE = re.compile(
    r"(?<![\w.,])(?P<demi>(?:\+\s*/\s*-|±)\s*)?(?P<nombre>"
    r"\d{1,3}(?:[ \u00a0\u202f.]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)\s*"
    r"(?:(?P<unite>[kKM]?VA|[kKM]?[Ww][Hh]|[kKM]?W|kV|V(?=DC|AC|dc|ac|cc|ca)"
    r"|V|Ah|AH|A)(?:DC|AC|dc|ac|cc|ca)?|(?P<pile>batteries|blocs))"
    r"(?![A-Za-zÀ-ÿ])")
# Tensions du secteur et du bloc plomb courant : pas une invention.
_TENSIONS_COURANTES = {12, 220, 230, 240, 380, 400, 415}
_RE_REFERENCE = re.compile(
    r"(?<![\w-])(?=[A-Z0-9-]*\d[A-Z0-9-]*\d)(?=[A-Z0-9-]*[A-Z][A-Z0-9-]*[A-Z])"
    r"[A-Z0-9][A-Z0-9-]{5,}(?![\w-])")
_PAS_REFERENCE = re.compile(
    r"(?:ISO|IEC|IEEE|EN|NF|RFC|SHA|AES|USB|DDR|UTF|HTTP|WPA|TLS|RAID|WIFI|"
    r"CAT|RJ|IP|IPV|PCL|CHOIX)-?\d|\d+-?[A-Z]+$")
_RE_SUPPOSE = re.compile(r"hypothe|suppos|\bexemples?\b(?!-)|estim|imagin|non verifi|"
                         r"a verifier|a confirmer|non trouv|pas trouv|introuv")


def _propre(texte):
    """Sans commandes, adresses, gras ni ligne CHOIX : ce qui s'affirme."""
    texte = re.sub(r"(?s)```.*?(?:```|$)", " ", str(texte or ""))
    texte = re.sub(r"(?m)^\s*CHOIX\s*:.*$", " ", texte)
    texte = re.sub(r"https?://\S+", " ", texte)
    return texte.replace("*", "").replace("`", "").replace("|", " ; ")


def _affirmations(texte):
    """Les phrases qui affirment ; une hypothèse dite comme telle est franche."""
    return [p for p in re.split(r"\n|;|(?<=[.!?])\s|\",\s*\"|\"\s*[{}\]]", _propre(texte))
            if p.strip() and not _RE_SUPPOSE.search(_sans_accents(p))]


def _techniques(texte):
    """[(valeur de base, unité, affiché)] ; « ±96 V » vaut 96 et 192 V."""
    sortie = []
    for m in _RE_TECHNIQUE.finditer(str(texte or "")):
        valeur = _valeur_nombre(m.group("nombre"))
        if valeur is None:
            continue
        if m.group("pile"):
            facteur, unite = 1, "batteries"
        else:
            facteur, unite = _UNITES[m.group("unite").lower()]
        affiche = " ".join(m.group(0).split())
        sortie.append((valeur * facteur, unite, affiche))
        if m.group("demi"):
            sortie.append((valeur * 2 * facteur, unite, affiche))
    return sortie


def _proche(a, b, tolerance="0.01"):
    return a == b or bool(b) and abs(a - b) <= abs(b) * Decimal(tolerance)


_RE_CALCULE = re.compile(r"(?:=|≈|\bsoit\b)\s*(?:≈|environ)?\s*$")


def _calcule_sur_place(valeur, phrase, debut):
    """« 8 000 W × 0,5 h = 4 000 Wh » : le calcul est écrit et il est juste."""
    if not _RE_CALCULE.search(phrase[:debut]):
        return False
    nombres = []
    for m in re.finditer(r"(" + _RE_NOMBRE + r")\s*(%)?", phrase):
        if m.start() >= debut and m.start() <= debut + 2:
            continue
        n = _valeur_nombre(m.group(1))
        if n:
            nombres += [1 + n / 100, 1 - n / 100, n / 100] if m.group(2) else [n]
    nombres = [n for n in nombres[:12] if n]
    for a in nombres:
        for b in nombres:
            for r in (a * b, a / b, a + b, a - b):
                for echelle in (1, 1000, Decimal("0.001")):
                    if r and _proche(valeur, r * echelle, "0.015"):
                        return True
                    for c in nombres:
                        if r and (_proche(valeur, r * c * echelle, "0.015")
                                  or _proche(valeur, r / c * echelle, "0.015")):
                            return True
    return False


def _ecarts_techniques(phrases, preuves, douteux):
    connus, libres = {}, set()
    for texte in preuves:
        for valeur, unite, _ in _techniques(texte):
            connus.setdefault(unite, set()).add(valeur)
        # « 20 x 12 V 9 Ah » lu sur une fiche : ce sont 20 blocs.
        for n, _, _ in _RE_BLOCS.findall(texte):
            connus.setdefault("batteries", set()).add(Decimal(n))
        # Sortie de calcul courte, sans unité : « courant = 185.2 ».
        if len(texte) <= 1500:
            for brut in re.findall(r"\d+(?:[.,]\d+)?", texte):
                n = Decimal(brut.replace(",", "."))
                if len(brut.replace(".", "").replace(",", "")) >= 3:
                    libres.add(n)
    suspects = {(v, u) for t in douteux for v, u, _ in _techniques(t)}
    a_voir = {}
    for phrase in phrases:
        for m in _RE_TECHNIQUE.finditer(phrase):
            for valeur, unite, affiche in _techniques(m.group(0))[:1]:
                if unite == "V" and valeur in _TENSIONS_COURANTES:
                    continue
                if unite == "batteries" and valeur < 2:
                    continue
                a_voir.setdefault((valeur, unite), [affiche, False])
                if (valeur, unite) not in suspects and \
                        _calcule_sur_place(valeur, phrase, m.start("nombre")):
                    a_voir[(valeur, unite)][1] = True
    ecarts = []
    for (valeur, unite), (affiche, calcule) in a_voir.items():
        if (valeur, unite) not in suspects and (
                calcule or any(_proche(valeur, c) for c in connus.get(unite, ()))
                or any(_proche(valeur, n * e) for n in libres for e in (1, 1000))):
            continue
        ecarts.append(affiche)
    return ecarts


def _ecarts_references(phrases, preuves):
    plat = re.sub(r"[^A-Z0-9]", "", " ".join(preuves).upper())
    ecarts = []
    for phrase in phrases:
        for reference in _RE_REFERENCE.findall(phrase):
            if _PAS_REFERENCE.match(reference) or reference in ecarts:
                continue
            if reference.replace("-", "") not in plat:
                ecarts.append(reference)
    return ecarts


def ecarts(reponse, preuves, technique=True, dates=True, douteux=()):
    """Tout ce que la réponse affirme sans preuve (8 au plus). ``douteux`` :
    valeurs qu'un agent a données sans les avoir lues."""
    preuves = [str(p) for p in preuves or () if p]
    phrases = _affirmations(reponse)
    sortie = ecarts_chiffres("\n".join(phrases), preuves, dates=dates)
    if technique:
        sortie += _ecarts_techniques(phrases, preuves, douteux)
        sortie += _ecarts_references(phrases, preuves)
    # Un prix ou une référence douteux, même écrits dans un résumé d'agent.
    texte = "\n".join(phrases)
    dits = {(v, m): a for v, m, a in _montants(texte)}
    references = set(_RE_REFERENCE.findall(texte))
    for doute in map(str, douteux):
        sortie += [dits[(v, m)] for v, m, _ in _montants(doute) if (v, m) in dits]
        sortie += [r for r in _RE_REFERENCE.findall(doute) if r in references]
    return list(dict.fromkeys(sortie))[:8]


# ── ce qui ne va pas ensemble, même bien lu ─────────────────────────────────
# Onduleurs : la puissance est dans la référence (SRV6KI, 9E10KI, SRTG10KXLI).
_RE_REF_KVA = re.compile(
    r"(?<![\w-])(?=[A-Z0-9]*[A-Z])[A-Z0-9]*?[A-Z](\d{1,3})K(?!VA|W)[A-Z][A-Z0-9-]*(?![\w-])")
_RE_KVA = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s*[kK][vV][aA]\b")
_RE_BLOCS = re.compile(
    r"(?<![\d.,])(\d{1,3})\s*(?:[x×]|blocs?|batteries|accus|[ée]l[ée]ments)\s*"
    r"(?:de\s+)?(\d{1,2})\s*V\s*[/,x×-]?\s*(?:de\s+)?(\d{1,3}(?:[.,]\d)?)\s*Ah")
_RE_DUREE = re.compile(r"(\d{1,3})\s*(min|minutes?|mn|h|heures?)\b")
_RE_PACK = re.compile(r"(?:pack|batteries?|coffret|armoire|module)s?\s+"
                      r"(?:de\s+batteries\s+)?(?:externes?|supplementaires?)"
                      r"|insuffisan|ne suffi|trop peu|pas assez")


def _fr(valeur):
    return f"{valeur:,.0f}".replace(",", " ")


def incoherences(reponse, demande="", autres=()):
    """Une puissance qui contredit la référence, des batteries trop petites
    pour l'autonomie demandée et rien qui le dit. 4 au plus."""
    texte = _propre(reponse)
    sortie = []
    refs = list(_RE_REF_KVA.finditer(texte))
    for i, m in enumerate(refs):
        fin = refs[i + 1].start() if i + 1 < len(refs) else len(texte)
        suite = re.split(r"\n\s*\n", texte[m.end():min(fin, m.end() + 250)])[0]
        ligne = texte[texte.rfind("\n", 0, m.start()) + 1:m.start()]
        kva = _RE_KVA.search(suite) or (
            _RE_KVA.search(ligne) if not _RE_REF_KVA.search(ligne) else None)
        attendu = Decimal(m.group(1))
        if kva and attendu and Decimal(kva.group(1).replace(",", ".")) != attendu:
            sortie.append(f"{m.group(0)} annoncé à {kva.group(1)} kVA "
                          f"(référence : {m.group(1)} kVA)")
    puissances = [v for v, u, _ in _techniques(demande) if u == "W"]
    duree = _RE_DUREE.search(_sans_accents(demande))
    if puissances and duree and not _RE_PACK.search(_sans_accents(texte)):
        minutes = int(duree.group(1)) * (60 if duree.group(2)[0] == "h" else 1)
        besoin = max(puissances) * minutes / 60
        # Seulement les batteries d'un appareil dont la réponse parle.
        for source in (texte, *(a for a in autres
                                if any(r.group(0) in a for r in refs))):
            for n, v, ah in _RE_BLOCS.findall(source):
                energie = int(n) * int(v) * Decimal(ah.replace(",", "."))
                if energie < besoin:
                    sortie.append(f"{n} × {v} V {ah} Ah = {_fr(energie)} Wh pour "
                                  f"{_fr(besoin)} Wh demandés")
    return list(dict.fromkeys(sortie))[:4]


def est_incoherence(libelle):
    return " annoncé à " in libelle or libelle.endswith(" demandés")


def cite_un_modele(texte):
    return any(not _PAS_REFERENCE.match(r)
               for r in _RE_REFERENCE.findall(_propre(texte)))


def suppositions(mission, demande):
    """Valeurs techniques que SAM ajoute sans que l'utilisateur les ait dites."""
    return _ecarts_techniques(_affirmations(mission), [str(demande or "")], ())[:8]


def tension_lue(tension, textes):
    """La tension des batteries est-elle écrite quelque part ?"""
    return any(unite == "V" and _proche(valeur, tension)
               for texte in textes for valeur, unite, _ in _techniques(texte))


def extraits(resumes, lus, maxi=18000):
    """Passages lus autour des valeurs des résumés, pour le Vérificateur."""
    cles = []
    for resume in resumes:
        texte = _propre(resume)
        cles += [m.group("nombre") for regle in (_RE_MONTANT, _RE_TECHNIQUE)
                 for m in regle.finditer(texte)]
        cles += _RE_REFERENCE.findall(texte)
    morceaux, pris = [], 0
    for cle in dict.fromkeys(cles):
        motif = r"[\s\u00a0\u202f.,]?".join(map(re.escape, re.sub(r"[\s\u00a0\u202f]", "", cle)))
        for lu in lus:
            m = re.search(r"(?<!\w)" + motif + r"(?!\d)", lu)
            if m:
                morceau = " ".join(lu[max(0, m.start() - 200):m.end() + 200].split())
                if morceau not in morceaux:
                    morceaux.append(morceau)
                    pris += len(morceau)
                break
        if pris > maxi - 500:
            break
    return "\n---\n".join(morceaux)[:maxi]


def ecarts_chiffres(reponse, preuves, dates=True):
    """Montants (avec monnaie) et dates de la réponse absents des
    preuves et qui ne sont pas un total simple (somme, quantité ×
    prix) de montants connus. Dans le doute, rien n'est signalé :
    une fausse alerte coûte plus cher qu'un oubli."""
    connus = {}

    def noter(valeur, monnaie):
        connus.setdefault(monnaie, []).append(valeur)
        # Parité fixe : le même prix écrit dans l'autre monnaie est connu.
        if monnaie == "EUR":
            connus.setdefault("XOF", []).append(valeur * _EUR_XOF)
        elif monnaie == "XOF":
            connus.setdefault("EUR", []).append(valeur / _EUR_XOF)

    for texte in preuves or ():
        for valeur, monnaie, _ in _montants(texte):
            noter(valeur, monnaie)
    dates_connues = set()
    for texte in preuves or ():
        dates_connues.update(d for d, _ in _dates(texte))
    # Quantités connues : entiers des preuves et de la réponse.
    quantites = set()
    for texte in list(preuves or ()) + [reponse]:
        for brut in re.findall(r"(?<![\d.,])\d{1,6}(?![\d.,])",
                               str(texte or "")):
            quantites.add(int(brut))
    taux = {Decimal(t.replace(",", ".")) / 100 for texte in
            list(preuves or ()) + [reponse]
            for t in re.findall(r"(\d{1,2}(?:[.,]\d{1,2})?)\s*%", str(texte or ""))}
    # Page ou tableau sans monnaie à côté du nombre : connu quand même.
    nus = {_valeur_nombre(brut) for texte in preuves or ()
           for brut in re.findall(_RE_NOMBRE, str(texte or ""))}
    a_voir = {}
    for valeur, monnaie, affiche in _montants(reponse):
        if valeur >= 1000 and valeur in nus:
            noter(valeur, monnaie)
        a_voir.setdefault((valeur, monnaie), affiche)
    # Une ligne expliquée (quantité × prix) sert à expliquer le total, même
    # écrit avant elle : on repasse tant qu'un montant s'explique.
    avance = True
    while a_voir and avance:
        avance = False
        for valeur, monnaie in list(a_voir):
            if _montant_explique(valeur, connus.get(monnaie, []),
                                 quantites, taux):
                del a_voir[(valeur, monnaie)]
                noter(valeur, monnaie)
                avance = True
    ecarts = list(a_voir.values())
    for date_iso, affiche in _dates(reponse) if dates else ():
        if date_iso not in dates_connues and affiche not in ecarts:
            ecarts.append(affiche)
    return ecarts[:8]


def _montant_explique(valeur, valeurs, quantites, taux=()):
    if not valeurs:
        return False
    # Taxe, remise ou marge dont le pourcentage est écrit.
    for t in taux:
        for connue in valeurs:
            for attendue in (connue * t, connue * (1 + t), connue * (1 - t)):
                if attendue and abs(valeur - attendue) <= abs(attendue) * Decimal("0.005"):
                    return True
    # Connu, ou arrondi proche d'un connu (doute : rien signaler).
    for connue in valeurs:
        if valeur == connue:
            return True
        if connue and abs(valeur - connue) <= abs(connue) * Decimal("0.005"):
            return True
    # Quantité × prix connu.
    for prix in valeurs:
        if prix > 0:
            quotient = valeur / prix
            if quotient == quotient.to_integral_value() \
                    and 2 <= quotient <= 100000 \
                    and int(quotient) in quantites:
                return True
    # Somme de montants connus (totaux de lignes) : sommes partielles
    # bornées, chaque montant compté autant de fois qu'il apparaît.
    sommes = {Decimal(0)}
    for connue in valeurs[:40]:
        nouvelles = {s + connue for s in sommes
                     if s + connue <= valeur * Decimal("1.005")}
        sommes |= nouvelles
        if len(sommes) > 20000:
            break
        if any(abs(valeur - s) <= abs(s) * Decimal("0.005")
               for s in sommes if s):
            return True
    return False
