import { commandeMedia } from '../commandeMedia'
import { piloterMedia } from '../media'
import { type EtatSante } from '../monpc'
import { type SectionParametres } from '../parametres'
import { type Collage, type Fichier, composerMessage } from '../pieces'
import { type AnalyseSlash, analyserSlash } from '../slash'
import { arreter as arreterVoix } from '../voix'
import { app } from '../wails'
import { useCallback, useRef } from 'react'
import { type Panneau } from './outils'
import type { useTour } from './useTour'
import type { usePages } from './usePages'
import type { useEtats } from './useEtats'

export function useActions(p: ReturnType<typeof useTour> & ReturnType<typeof usePages> & ReturnType<typeof useEtats>) {
  const { allerSection, autorisation, changerParametre, dernierEnvoiBrut, enTour, envoyer, godmodeAttente,
  memoriserFichiersConnus, ouvrirVolet, parametres, setAvisSaisie, setErreurVoix, setMonpcEtat,
  setTexteSaisi, suiteProposee, webSearch } = p
  const zoneChatRef = useRef<HTMLElement | null>(null)
  // ── slash (lot 4) : la barre ne connaît que le texte ; l'analyse et
  // l'exécution vivent ici (bindings + panneaux + transcript). « //… »
  // envoie le texte littéral (sans un slash).
  const ouvrirSectionParametres = useCallback((section: SectionParametres) => {
    allerSection(section, true)
    ouvrirVolet('parametres')
  }, [allerSection, ouvrirVolet])

  // Le menu avatar rouvre toujours sur Apparence (la section est un état de
  // navigation interne, pas une préférence persistée).
  const ouvrirPanneauMenu = useCallback(
    (panneau: Panneau) => {
      if (panneau === 'parametres') allerSection('apparence', true)
      ouvrirVolet(panneau)
    },
    [allerSection, ouvrirVolet],
  )

  const executerSlash = useCallback(
    (analyse: AnalyseSlash) => {
      const erreur = (message: string) => envoyer({ type: 'erreur', message })
      switch (analyse.nom) {
        case 'nouvelle':
          app.NouvelleSession()
          return
        case 'sessions': {
          void app
            .ListerSessions()
            .then((toutes) => {
              const sessions = toutes.filter((s) => !s.resume || s.discute)
              if (sessions.length === 0) {
                envoyer({ type: 'execOutput', texte: 'Aucune session.\n' })
                return
              }
              for (const session of sessions) {
                envoyer({ type: 'execOutput', texte: `• ${session.titre || 'Sans titre'}\n` })
              }
            })
            .catch((e: unknown) => {
              erreur(
                `Sessions indisponibles : ${e instanceof Error ? e.message : 'SAM ne répond pas'}.`,
              )
            })
          return
        }
        case 'compact':
          app.Compacter()
          return
        case 'exit':
          try {
            app.quitter()
          } catch (e: unknown) {
            erreur(e instanceof Error ? e.message : 'Quitter impossible.')
          }
          return
        case 'models':
          ouvrirSectionParametres('api')
          return
        case 'permission': {
          if (analyse.args.length > 1) {
            erreur(`Trop d’arguments : /permission [auto|lecture|ecriture].`)
            return
          }
          const valeur = (analyse.args[0] ?? '').toLowerCase()
          if (!valeur) {
            ouvrirSectionParametres('agent')
            return
          }
          if (!['auto', 'lecture', 'ecriture'].includes(valeur)) {
            erreur(`Valeur invalide : ${analyse.args[0]} (auto, lecture ou ecriture).`)
            return
          }
          changerParametre('permission', valeur)
          return
        }
        case 'chat':
          changerParametre('mode_agent', 'chat')
          return
        case 'agent':
          changerParametre('mode_agent', 'agent')
          return
        case 'web': {
          if (analyse.args.length > 1) {
            erreur(`Trop d’arguments : /web [on|off].`)
            return
          }
          const valeur = (analyse.args[0] ?? '').toLowerCase()
          if (!valeur) {
            changerParametre('web_defaut', !webSearch)
            return
          }
          if (['on', 'oui', 'activer', 'true', '1'].includes(valeur)) {
            changerParametre('web_defaut', true)
            return
          }
          if (['off', 'non', 'desactiver', 'désactiver', 'false', '0'].includes(valeur)) {
            changerParametre('web_defaut', false)
            return
          }
          erreur(`Valeur invalide : ${analyse.args[0]} (on ou off).`)
          return
        }
        case 'skills':
          ouvrirSectionParametres('competences')
          return
        case 'theme': {
          if (analyse.args.length > 1) {
            erreur(`Trop d’arguments : /theme [clair|sombre].`)
            return
          }
          const valeur = (analyse.args[0] ?? '').toLowerCase()
          if (!valeur) {
            changerParametre('theme', parametres.theme === 'sombre' ? 'clair' : 'sombre')
            return
          }
          if (valeur !== 'clair' && valeur !== 'sombre') {
            erreur(`Valeur invalide : ${analyse.args[0]} (clair ou sombre).`)
            return
          }
          changerParametre('theme', valeur)
          return
        }
        case 'contexte':
          ouvrirVolet('contexte')
          return
        case 'credit':
          ouvrirSectionParametres('credit')
          return
        case 'memoriser': {
          const texte = analyse.args[0] ?? ''
          if (!texte.trim()) {
            erreur('Texte manquant : /memoriser <texte>.')
            return
          }
          app.Memoriser(texte)
          return
        }
        case 'memoire':
          ouvrirVolet('memoire')
          return
        case 'oublier': {
          const numero = analyse.args[0] ?? ''
          if (analyse.args.length > 1 || !/^[1-9]\d*$/.test(numero)) {
            erreur(`Numéro invalide : ${numero || '—'} (/oublier <n>, n ≥ 1).`)
            return
          }
          app.Oublier(numero)
          return
        }
        case 'help':
          ouvrirVolet('aide')
          return
        default:
          erreur(`Commande inconnue : /${analyse.nom} — essaie /help.`)
          return
      }
    },
    [changerParametre, ouvrirSectionParametres, ouvrirVolet, parametres.theme, webSearch],
  )
  // ── actions (bindings ; les réponses arrivent en pont:*) ──
  // Rend « slash » (commande exécutée, pièces jointes gardées) ou
  // « message » (envoyé avec les pièces jointes, à vider).
  const envoyerMessage = useCallback(
    (texte: string, pieces?: { collage: Collage | null; fichiers: Fichier[] }): 'slash' | 'message' | 'media' => {
      arreterVoix()
      setErreurVoix(null)
      if (godmodeAttente) {
        void app.GodmodeDeverrouiller(texte)
        return 'slash'
      }
      if (texte.trim() === '/hajrudin' || texte.trim() === '/hajrudin off') {
        app.EnvoyerMessage(texte.trim())
        return 'slash'
      }
      if (!pieces?.collage && !pieces?.fichiers.length) {
        const action = commandeMedia(texte)
        const fait = action && piloterMedia(action)
        if (fait) {
          setAvisSaisie(fait)
          return 'media'
        }
      }
      dernierEnvoiBrut.current = texte
      const analyse = analyserSlash(texte.trim())
      if (analyse?.litteral !== undefined) {
        texte = analyse.litteral
      } else if (analyse) {
        executerSlash(analyse)
        return 'slash'
      }
      if (pieces) {
        memoriserFichiersConnus(pieces.fichiers)
        texte = composerMessage(texte, pieces.collage, pieces.fichiers)
      }
      app.EnvoyerMessage(texte)
      // §7.5 : le message mis en file s'affiche immédiatement (ruling Task 9 :
      // ordre chronologique — bloc de l'agent vivant en haut, message en dessous).
      envoyer({ type: 'messageUtilisateur', texte })
      return 'message'
    },
    [executerSlash, godmodeAttente, memoriserFichiersConnus],
  )
  // Lot 14e : clic sur une réponse suggérée → même chemin que la barre de
  // saisie, sans toucher au texte déjà saisi ni aux fichiers joints.
  const surChoix = useCallback(
    (texte: string) => {
      if (enTour || autorisation !== null || suiteProposee || godmodeAttente) return
      envoyerMessage(texte)
    },
    [enTour, autorisation, suiteProposee, godmodeAttente, envoyerMessage],
  )

  // Lot 16A « Demander à SAM » : retour au chat, question posée dans la
  // saisie SANS l'envoyer. Choix brouillon : un texte déjà saisi n'est
  // jamais écrasé — la question est ajoutée à la suite, séparée par un
  // espace. Même garde que Résumer/surChoix (tour, autorisation, suite,
  // Godmode) : le texte ne part jamais comme mot de passe.
  const demanderMonPC = useCallback(
    (question: string) => {
      if (enTour || autorisation !== null || suiteProposee || godmodeAttente) return
      ouvrirVolet(null)
      setTexteSaisi((avant) =>
        avant.trim() ? `${avant.replace(/\s+$/, '')} ${question}` : question)
      window.requestAnimationFrame(() => {
        const champ = zoneChatRef.current?.querySelector('.champ-message-saisie') as HTMLTextAreaElement | null
        champ?.focus()
        try {
          champ?.setSelectionRange(champ.value.length, champ.value.length)
        } catch { /* input */ }
      })
    },
    [enTour, autorisation, suiteProposee, godmodeAttente, ouvrirVolet],
  )

  // Lot 16A « Vérifier maintenant » : retour immédiat de Go (enCours
  // dit si le relevé est parti, anti-spam sinon) ; la fin arrive par
  // l'événement « monpc:maj » ci-dessus, qui relit MonPCEtat.
  const verifierMonPC = useCallback(async (): Promise<EtatSante | null> => {
    try {
      const etat = await app.MonPCVerifierMaintenant()
      if (etat) setMonpcEtat(etat)
      return etat ?? null
    } catch {
      return null
    }
  }, [])

  const ignorerConseilMonPC = useCallback(async (id: string): Promise<EtatSante | null> => {
    try {
      const etat = await app.MonPCIgnorerConseil(id)
      if (etat) setMonpcEtat(etat)
      return etat ?? null
    } catch {
      return null
    }
  }, [])

  return { demanderMonPC, envoyerMessage, executerSlash, ignorerConseilMonPC, ouvrirPanneauMenu,
  ouvrirSectionParametres, surChoix, verifierMonPC, zoneChatRef }
}
