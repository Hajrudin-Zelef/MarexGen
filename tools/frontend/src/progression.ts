// Progression visible : étape en mots simples, pourcentage réel seulement.
// Quand le pourcentage est inconnu (-1), la barre ondule sans chiffre.
import type { Etape, Progression, Resultat } from './outils'

export function libelleEtape(etape: Etape): string {
  switch (etape) {
    case 'telechargement':
      return 'Je télécharge'
    case 'verification':
      return 'Je vérifie'
    case 'installation':
      return "J'installe"
    case 'controle':
      return 'Je contrôle'
    case 'pret':
      return "C'est prêt"
    default:
      return "J'installe"
  }
}

// Pourcentage affichable, ou null quand il est inconnu (jamais inventé).
export function pourcentConnu(progression?: Progression): number | null {
  if (!progression || progression.pourcent < 0) return null
  return Math.min(100, Math.max(0, Math.round(progression.pourcent)))
}

export interface ProgressionGenerale {
  // « 3 sur 5 : j'installe Filee »
  phrase: string
  // Pourcentage général réel, ou null si l'outil en cours est inconnu.
  pourcent: number | null
  rang: number
  total: number
}

// Progression de « Tout installer » : les outils finis comptent plein,
// celui en cours compte son pourcentage réel. Inconnu : pas de chiffre.
export function progressionGenerale(
  ids: string[],
  noms: Record<string, string>,
  finis: number,
  courant: Progression | null,
  verbe = "j'installe",
): ProgressionGenerale | null {
  if (ids.length === 0) return null
  const rang = Math.min(finis + 1, ids.length)
  const idCourant = courant?.id ?? ids[finis] ?? ids[ids.length - 1]!
  const nom = noms[idCourant] ?? idCourant
  const connu = pourcentConnu(courant ?? undefined)
  return {
    phrase: `${rang} sur ${ids.length} : ${verbe} ${nom}`,
    pourcent:
      connu === null
        ? null
        : Math.min(100, Math.round(((finis + connu / 100) / ids.length) * 100)),
    rang,
    total: ids.length,
  }
}

export interface ResumeTout {
  texte: string
  // Premier outil à revoir, pour le bouton qui mène à sa carte.
  aRevoir: string | null
  reussis: number
  echoues: number
}

// Résumé qui reste affiché à la fin de « Tout installer ».
export function resumeTout(
  resultats: Resultat[],
  genre: 'installer' | 'mettre-a-jour' = 'installer',
): ResumeTout | null {
  if (resultats.length === 0) return null
  const echoues = resultats.filter((r) => !r.ok)
  const reussis = resultats.length - echoues.length
  if (echoues.length === 0) {
    return {
      texte:
        genre === 'mettre-a-jour'
          ? reussis === 1
            ? '1 outil mis à jour'
            : `${reussis} outils mis à jour`
          : reussis === 1
            ? '1 outil installé'
            : `${reussis} outils installés`,
      aRevoir: null,
      reussis,
      echoues: 0,
    }
  }
  return {
    texte:
        genre === 'mettre-a-jour'
          ? `${reussis} mis à jour, ${echoues.length} à revoir`
          : `${reussis} installé${reussis > 1 ? 's' : ''}, ${echoues.length} à revoir`,
    aRevoir: echoues[0]!.id,
    reussis,
    echoues: echoues.length,
  }
}
