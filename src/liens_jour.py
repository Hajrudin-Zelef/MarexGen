"""Liens du jour des Actualités : lecture de l'état pour SAM.

SAM peut dire ce qui reste à envoyer, jamais le marquer : le refus est
dans marquer_envoye() elle-même, pas seulement dans la ligne de
commande. Seul le clic de l'utilisateur dans Actualités > Liens du
jour marque un envoi (côté Go).
"""

import argparse
import json
import os
import sys


def _etat(dossier_app):
    chemin = os.path.join(dossier_app, "actualites", "etat-liens.json")
    try:
        with open(chemin, encoding="utf-8") as f:
            etat = json.load(f)
    except (OSError, ValueError):
        return {}
    jours = etat.get("jours") if isinstance(etat, dict) else None
    return jours if isinstance(jours, dict) else {}


def reste_a_envoyer(dossier_app):
    """(jours, articles) pas encore envoyés, et le détail par jour."""
    detail = []
    articles = 0
    for jour in sorted(_etat(dossier_app)):
        entrees = _etat(dossier_app)[jour]
        if not isinstance(entrees, list):
            continue
        attente = [e for e in entrees
                   if isinstance(e, dict) and not e.get("envoye")]
        if attente:
            detail.append((jour, len(attente)))
            articles += len(attente)
    return len(detail), articles, detail


def phrase_reste(dossier_app):
    jours, articles, detail = reste_a_envoyer(dossier_app)
    if articles == 0:
        return "Rien à envoyer : tous les liens du jour sont marqués envoyés."
    mot_jour = "jour" if jours == 1 else "jours"
    mot_article = "article" if articles == 1 else "articles"
    lignes = [f"Il te reste {jours} {mot_jour} de liens à envoyer "
              f"({articles} {mot_article}) :"]
    lignes += [f"- {jour} : {nombre}" for jour, nombre in detail]
    lignes.append("Ouvre Actualités > Liens du jour pour copier et "
                  "marquer comme envoyé.")
    return "\n".join(lignes)


def marquer_envoye(dossier_app, jour=None):
    """Refusé, toujours : marquer un envoi est le clic de l'utilisateur
    dans l'appli, jamais un acte de SAM, quelle que soit la demande."""
    raise PermissionError(
        "Je ne peux pas marquer les liens comme envoyés : c'est ton clic "
        "dans Actualités > Liens du jour, après l'envoi.")


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:       # noqa
        pass
    analyseur = argparse.ArgumentParser(description="Liens du jour MarexGen")
    analyseur.add_argument("commande", choices=("etat", "marquer-envoye"))
    analyseur.add_argument("--dossier", required=True)
    analyseur.add_argument("--jour", default=None)
    args = analyseur.parse_args(argv)
    if args.commande == "marquer-envoye":
        try:
            marquer_envoye(args.dossier, args.jour)
        except PermissionError as e:
            print(f"Erreur : {e}")
            return 1
    print(phrase_reste(args.dossier))
    return 0


if __name__ == "__main__":
    sys.exit(main())
