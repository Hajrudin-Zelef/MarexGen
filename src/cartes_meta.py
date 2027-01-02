"""Lot 19-57 : l'état de preuve des cartes, calculé par l'application.

À la fin du tour, après la correction automatique des chiffres, le
pont lit les cartes « fiche » de la réponse finale et ajoute à
``tour_fin.meta`` une liste courte ``cartes`` (20 au plus) :
``{"url", "valeur", "image", "prix"}`` avec ``prix`` = ``"vu"``,
``"a_verifier"`` ou ``""``. L'écran retrouve sa fiche par ``url`` et
``valeur``. SAM n'écrit jamais cet état.

« Prix vu sur la page » seulement si le montant de la carte est dans
le texte lu à cette adresse, pendant ce tour ou plus tôt dans la
discussion. Comparaison par ``preuves`` (même montant, autre
écriture : « 1 250 000 FCFA » = « 1.250.000 F CFA » = « 1250000
XOF »), jamais une deuxième lecture de prix. Dans le doute,
``a_verifier`` : un faux « vu » est la pire erreur du lot. Un prix
converti dans une autre monnaie n'est pas vu, sauf si le montant
d'origine est aussi écrit sur la carte et trouvé sur la page. Une
valeur déjà dans ``non_verifie`` est toujours ``a_verifier``.

Les textes lus par page sont retrouvés par leur en-tête
« Page : … / Adresse : … » (outil page_lire des agents) ou
« Titre : … / Adresse : … » (page sans fenêtre), dans les sorties
d'outils de la discussion et les lectures des agents de ce tour.
Tout le reste (résumés, extraits de recherche, réponses de SAM)
n'est pas un texte lu à une adresse : dans le doute, rien.
"""

import json
import re
from decimal import Decimal

import images_pages
import preuves

MAX_CARTES = 20
MAX_URL = 600
MAX_VALEUR = 120

# ── découpage des cartes : réplique fidèle de decouperCartes
# (win/frontend/src/reponse.ts) et des fences de code-montre.ts.
# Une carte citée dans un bloc de code ne compte pas. ────────────────
_OUVERTURE_FENCE = re.compile(r"^([ \t]{0,3}(?:>[ \t]?)*|[ \t]{4,})(`{3,}|~{3,})(.*)$")
_FERMETURE_FENCE = re.compile(r"^([ \t]{0,3}(?:>[ \t]?)*|[ \t]{4,})(`{3,}|~{3,})[ \t]*$")
_CARTE_EN_LIGNE = re.compile(r"^\s*:::carte\s+(.+?)\s*:::\s*$")
_CARTE_OUVERTURE = re.compile(r"^\s*:::carte\s*(\S.*)?$")
_CARTE_RESTE = re.compile(r"^\s*:::carte\s*(.*)$")
_CARTE_FERMETURE = re.compile(r":::\s*$")


def _ouverture_fence(ligne):
    m = _OUVERTURE_FENCE.match(ligne.rstrip("\r"))
    if not m:
        return None
    fence, info = m.group(2), m.group(3)
    if fence.startswith("`") and "`" in info:
        return None
    return fence[0], len(fence)


def _fermeture_fence(ligne, fence):
    m = _FERMETURE_FENCE.match(ligne.rstrip("\r"))
    if not m:
        return False
    fermante = m.group(2)
    return fermante.startswith(fence[0]) and len(fermante) >= fence[1]


def decouper_cartes(contenu):
    """Les contenus JSON des segments « carte » complets, dans
    l'ordre. Même règles que l'écran : forme sur une ligne, ouverture
    suivie du début du JSON, fermeture collée au JSON, carte citée
    dans un bloc de code ignorée, carte non fermée ignorée."""
    cartes = []
    dans_carte = False
    json_lignes = []
    fence = None
    for ligne in str(contenu or "").split("\n"):
        if not dans_carte and fence:
            if _fermeture_fence(ligne, fence):
                fence = None
            continue
        if not dans_carte:
            ouverture = _ouverture_fence(ligne)
            if ouverture:
                fence = ouverture
                continue
        en_ligne = _CARTE_EN_LIGNE.match(ligne) if not dans_carte else None
        if en_ligne:
            cartes.append(en_ligne.group(1))
        elif not dans_carte and _CARTE_OUVERTURE.match(ligne):
            reste = _CARTE_RESTE.match(ligne).group(1)
            dans_carte = True
            json_lignes = [reste] if reste else []
        elif dans_carte and _CARTE_FERMETURE.search(ligne):
            avant = _CARTE_FERMETURE.sub("", ligne).rstrip()
            if avant:
                json_lignes.append(avant)
            cartes.append("\n".join(json_lignes))
            dans_carte = False
        elif dans_carte:
            json_lignes.append(ligne)
    return cartes


def fiches(reponse):
    """Les fiches de la réponse finale (dicts), dans l'ordre : une
    carte fiche seule, ou un tableau de fiches. JSON illisible ou
    autre type de carte : ignoré, comme à l'écran."""
    trouvees = []
    for source in decouper_cartes(reponse):
        try:
            donnees = json.loads(source)
        except ValueError:
            continue
        if isinstance(donnees, list):
            if donnees and all(isinstance(x, dict)
                               and x.get("type") == "fiche"
                               for x in donnees):
                trouvees.extend(donnees)
        elif isinstance(donnees, dict) and donnees.get("type") == "fiche":
            trouvees.append(donnees)
    return trouvees


# ── textes lus, par adresse ───────────────────────────────────────────
_EN_TETE_PAGE = re.compile(
    r"(?m)^(?:Page|Titre) : [^\n]*\nAdresse : (https://\S+)[ \t]*\r?$")
# Fin d'une page lue : agents_outils.MARQUE_FIN, page_service.FIN_TEXTE_LU.
_FIN_PAGE = re.compile(
    r"【FIN DE L'INFORMATION LUE】|(?m:^\(fin du texte lu\)[ \t]*\r?$)")


def textes_par_url(textes):
    """{adresse normalisée: [textes lus à cette adresse]} depuis des
    sorties d'outils. Seuls les en-têtes de page lue comptent ; une
    fiche de collectes (« Fiche : … ») n'est pas la page. La même
    sortie peut porter ensuite un autre site ou une recherche : sans
    marque de fin, la page n'est pas une preuve. Un en-tête écrit dans
    le texte d'une page ne compte pas."""
    par_url = {}
    for texte in textes or ():
        texte = str(texte or "")
        place = 0
        while en_tete := _EN_TETE_PAGE.search(texte, place):
            fin = _FIN_PAGE.search(texte, en_tete.end())
            if not fin:
                break
            place = fin.end()
            url = images_pages.normaliser_url(en_tete.group(1))
            if url:
                par_url.setdefault(url, []).append(
                    texte[en_tete.end():fin.start()])
    return par_url


# ── état du prix ──────────────────────────────────────────────────────
def _texte_de(valeur):
    if isinstance(valeur, str):
        return valeur.strip()
    if isinstance(valeur, (int, float)) and not isinstance(valeur, bool):
        return str(valeur)
    return ""


def _montants_carte(fiche):
    """(montants de la valeur, montants de toute la carte). Le prix
    affiché est dans « valeur » ; le montant d'origine d'une
    conversion peut être dans les détails."""
    valeur = _texte_de(fiche.get("valeur"))
    details = fiche.get("details")
    lignes = [valeur]
    if isinstance(details, list):
        lignes += [_texte_de(d) for d in details if _texte_de(d)]
    de_la_valeur = [(v, m) for v, m, _ in preuves._montants(valeur)]
    de_la_carte = [(v, m) for ligne in lignes
                   for v, m, _ in preuves._montants(ligne)]
    return de_la_valeur, de_la_carte


def _converti_de(montant, origine):
    """Le montant est-il la conversion EUR/XOF de l'origine (parité
    fixe de preuves.py, arrondi toléré) ?"""
    valeur, monnaie = montant
    valeur_origine, monnaie_origine = origine
    if {monnaie, monnaie_origine} != {"EUR", "XOF"}:
        return False
    attendu = valeur_origine * preuves._EUR_XOF \
        if monnaie_origine == "EUR" else valeur_origine / preuves._EUR_XOF
    return bool(attendu) and abs(valeur - attendu) <= \
        abs(attendu) * Decimal("0.01")


def _etat_prix(fiche, textes_lus, sans_preuve):
    de_la_valeur, de_la_carte = _montants_carte(fiche)
    if not de_la_valeur:
        return ""                        # pas de prix : pas d'état
    # Déjà signalée sans preuve : toujours à vérifier, même si un
    # texte lu contient le montant (il peut venir d'ailleurs).
    if any(montant in sans_preuve for montant in de_la_valeur):
        return "a_verifier"
    sur_la_page = {(v, m) for texte in textes_lus
                   for v, m, _ in preuves._montants(texte)}
    origines_vues = [montant for montant in de_la_carte
                     if montant in sur_la_page]
    for montant in de_la_valeur:
        if montant in sur_la_page:
            continue
        # Converti : vu seulement si l'origine est sur la carte ET
        # sur la page. Sinon, doute : à vérifier.
        if any(_converti_de(montant, origine)
               for origine in origines_vues):
            continue
        return "a_verifier"
    return "vu"


def meta_cartes(reponse, textes_lus_par_url, non_verifie=(),
                image_pour=None):
    """La liste ``cartes`` de tour_fin.meta, 20 entrées au plus.
    ``textes_lus_par_url`` : sortie de ``textes_par_url``.
    ``image_pour`` : adresse de page -> photo gardée (ou "").
    Une fiche sans url https est ignorée ; sans prix, prix = ""."""
    sans_preuve = {(v, m) for valeur in non_verifie or ()
                   for v, m, _ in preuves._montants(str(valeur))}
    entrees, vues = [], set()
    for fiche in fiches(reponse):
        url = _texte_de(fiche.get("url"))
        normalisee = images_pages.normaliser_url(url)
        if not normalisee or len(url) > MAX_URL:
            continue                     # https seulement, sinon ignorée
        valeur = _texte_de(fiche.get("valeur"))[:MAX_VALEUR]
        if (url, valeur) in vues:
            continue
        vues.add((url, valeur))
        image = ""
        if image_pour is not None:
            try:
                candidate = image_pour(url)
            except Exception:
                candidate = ""
            if isinstance(candidate, str) and \
                    candidate.lower().startswith("https://") \
                    and len(candidate) <= MAX_URL:
                image = candidate
        entrees.append({
            "url": url,
            "valeur": valeur,
            "image": image,
            "prix": _etat_prix(
                fiche, (textes_lus_par_url or {}).get(normalisee, ()),
                sans_preuve),
        })
        if len(entrees) >= MAX_CARTES:
            break
    return entrees
