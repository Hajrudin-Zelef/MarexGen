// Le robot guide : une phrase selon la situation, rien d'autre.
// Logique pure, testée sans fenêtre. La phrase ne change que si la
// situation change (mêmes entrées, même phrase).
import { aInstaller, estPret, type Etape, type VueOutil } from './outils'
import type { HumeurRobot } from './repris/components/Robot'

export interface ProblemeRobot {
  id: string
  nom: string
  raison: string
}

export type ActionRobot = 'tout-installer' | 'relier-browse' | 'reessayer'

export interface GuideRobot {
  phrase: string
  humeur: HumeurRobot
  role: 'status' | 'alert'
  action?: { genre: ActionRobot; libelle: string; id?: string }
  // Lot 19-4, défaut 3 : false = pas de bouton Fermer dans la bulle
  // (phrase licence : fermer ne servait à rien).
  fermer?: boolean
  // Plusieurs problèmes : la liste, chacun avec son Réessayer.
  problemes: ProblemeRobot[]
}

export interface SituationRobot {
  vues: VueOutil[]
  // Outil en cours d'installation, s'il y en a un.
  enCoursId?: string | null
  etape?: Etape
  // Problèmes fermés par l'utilisateur : ils ne reviennent que s'ils
  // se reproduisent (l'appelant vide la liste au nouvel essai).
  problemesFermes?: ReadonlySet<string>
}

export function guideRobot(situation: SituationRobot): GuideRobot {
  const { vues } = situation
  const fermes = situation.problemesFermes ?? new Set<string>()

  // 1. Un problème passe avant tout le reste, jusqu'à réglé ou fermé.
  const problemes = vues
    .filter((v) => v.etat === 'probleme' && !fermes.has(v.id))
    .map((v) => ({
      id: v.id,
      nom: v.nom,
      raison: v.raison || `${v.nom} n'a pas pu s'installer.`,
    }))
  if (problemes.length === 1) {
    const p = problemes[0]!
    return {
      phrase: p.raison,
      humeur: 'desole',
      role: 'alert',
      action: { genre: 'reessayer', libelle: 'Réessayer', id: p.id },
      problemes,
    }
  }
  if (problemes.length > 1) {
    return {
      phrase: `${problemes.length} outils ont un souci`,
      humeur: 'desole',
      role: 'alert',
      problemes,
    }
  }

  // 2. Une installation tourne.
  if (situation.enCoursId) {
    const vue = vues.find((v) => v.id === situation.enCoursId)
    const nom = vue?.nom ?? situation.enCoursId
    if (situation.enCoursId === 'hex') {
      return {
        phrase: "J'installe Hex. Quand sa fenêtre s'ouvre, choisis une voix en français.",
        humeur: 'travaille',
        role: 'status',
        problemes: [],
      }
    }
    if (situation.etape === 'telechargement') {
      return {
        phrase: `Je télécharge ${nom}. Garde cette fenêtre ouverte.`,
        humeur: 'travaille',
        role: 'status',
        problemes: [],
      }
    }
    return {
      phrase: `J'installe ${nom}. Garde cette fenêtre ouverte.`,
      humeur: 'travaille',
      role: 'status',
      problemes: [],
    }
  }

  // 3. Browse attend d'être relié.
  if (vues.some((v) => v.id === 'browse' && v.etat === 'a-relier')) {
    return {
      phrase: 'Il reste à relier Browse à ton navigateur.',
      humeur: 'repos',
      role: 'status',
      action: { genre: 'relier-browse', libelle: 'Relier Browse' },
      problemes: [],
    }
  }

  if (vues.length === 0) {
    return { phrase: "Je regarde ce qu'il y a sur ce PC…", humeur: 'travaille', role: 'status', problemes: [] }
  }

  const restantes = aInstaller(vues).length
  const prets = vues.filter(estPret).length

  // 4. Rien d'installé.
  if (prets === 0 && restantes > 0) {
    return {
      phrase: "Clique sur Tout installer, je m'occupe du reste.",
      humeur: 'repos',
      role: 'status',
      action: { genre: 'tout-installer', libelle: 'Tout installer' },
      problemes: [],
    }
  }

  // 5. Tout ce qui est conseillé est là.
  if (restantes === 0) {
    const toutDejaLa = vues.every((v) => v.etat === 'deja-sur-pc' || v.etat === 'copie')
    if (toutDejaLa) {
      return {
        phrase: "Tu as déjà tout, il n'y a rien à faire.",
        humeur: 'repos',
        role: 'status',
        problemes: [],
      }
    }
    return {
      phrase: 'Tout est prêt. Ferme et rouvre MarexGen.',
      humeur: 'repos',
      role: 'status',
      problemes: [],
    }
  }

  // 6. Une partie est là, il en reste.
  return {
    phrase: "Il en reste à installer\u00a0: clique sur Tout installer, je m'occupe du reste.",
    humeur: 'repos',
    role: 'status',
    action: { genre: 'tout-installer', libelle: 'Tout installer' },
    problemes: [],
  }
}
