// Barre de saisie (lot 14f) : MÊME composant et même logique pour l'accueil
// (centré) et la conversation (en bas) — la même instance React reste montée.
// De gauche à droite : + (menu), indicateurs d'état inhabituel (bouclier hors
// « lecture » / Godmode, globe barré si recherche web désactivée), texte
// « Demander à SAM » (textarea auto-extensible 1→8 lignes ; en attente
// Godmode : vrai input type=password), modèle (point accent, « … », infobulle),
// micro, puis Envoyer (visible avec texte ou pièce jointe) ou Arrêter.
// Menu + : Importer des fichiers, Presse-papiers, séparateur, Recherche web,
// Permission, Chat | Agent (en conversation), Compétences, Contexte.
import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ChangeEvent, KeyboardEvent as ClavierReact } from 'react'
import type { Modele } from './panneaux/Modeles'
import { PERMISSIONS, libellePermission } from '../parametres'
import { suggestionsSlash } from '../slash'
import { CONSIGNES_PRESSE_PAPIERS } from '../pieces'
import type { Collage, Fichier } from '../pieces'
import { PieceFichier } from './FichierCarte'
import type { EtatRaisonnement } from '../raisonnement'

export type { Fichier }

export const TAILLES_CONTEXTE = ['32K', '64K', '128K', '256K', '512K', '1M'] as const
export type TailleContexte = (typeof TAILLES_CONTEXTE)[number]

interface BarreSaisieProps {
  texte: string
  surTexte: (texte: string) => void
  surEnvoyer: () => void
  enTour: boolean
  surArreter: () => void
  suiteProposee: boolean
  surContinuer: (valeur: boolean) => void
  file: number
  modeles: Modele[] | null
  modeleActif: string | null
  surChoisirModele: (index: number) => void
  webSearch: boolean
  surWebSearch: (actif: boolean) => void
  permission: string
  surPermission: () => void
  contexteTaille: TailleContexte | null
  surContexteTaille: (taille: TailleContexte | null) => void
  fichiers: Fichier[]
  surFichiers: (fichiers: Fichier[]) => void
  surChoisirFichiers: () => void
  surApercuFichier?: (f: Fichier) => void
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
  surPressePapiers: (consigne: string) => void
  collage: Collage | null
  surRetirerCollage: () => void
  avis: string | null
  skillsDispo: string[]
  skillsActifs: string[]
  surSkills: (skills: string[]) => void
  dicteeDispo: boolean
  surMicroAbsent?: () => void // Hex absent : ouvre la page qui l’installe
  dicteeEnCours: boolean
  debutDictee: number | null
  erreurDictee: string | null
  modeAudio: string
  surDictee: () => void
  surAnnulerDictee: () => void
  surDemarrerVocal: () => void
  surVocal: (blob: Blob, extension: string, dureeSec: number) => void
  surAnnulerVocal: () => void
  surErreurVocale: (message: string) => void
  godmodeAttente?: boolean
  godmodeActif?: boolean
  surEchap?: () => void
  // Lot 14m : bouton cerveau (raisonnement par modèle).
  raisonnement?: EtatRaisonnement | null
  surRaisonnement?: () => void
  // Lot 14f : accueil (chat | agent sous la barre) et conversation (menu +).
  enAccueil?: boolean
  modeAgent?: string
  surModeAgent?: (mode: string) => void
}

// ── icônes SVG au trait, dessinées pour MarexGen (aucun autre produit) ──────
function IconeGlobe() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18" />
      <path d="M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z" />
    </svg>
  )
}

function IconeGlobeBarre() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18" />
      <path d="M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z" />
      <path d="M4 4l16 16" />
    </svg>
  )
}

function IconeCerveau() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M9.5 4a3 3 0 0 0-3 3 3 3 0 0 0-1.5 5.4A3 3 0 0 0 6.5 18a3 3 0 0 0 3 2 2.5 2.5 0 0 0 2.5-2.5V6.5A2.5 2.5 0 0 0 9.5 4Z" />
      <path d="M14.5 4a3 3 0 0 1 3 3 3 3 0 0 1 1.5 5.4A3 3 0 0 1 17.5 18a3 3 0 0 1-3 2 2.5 2.5 0 0 1-2.5-2.5" />
      <path d="M8 9h2M14 9h2M8 14h2M14 14h2" />
    </svg>
  )
}

function IconeMicro() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0" />
      <path d="M12 18v3" />
    </svg>
  )
}

function IconeBouclier() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z" />
    </svg>
  )
}

function IconeImport() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 4v10" />
      <path d="M8 10l4 4 4-4" />
      <path d="M4 17v2a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-2" />
    </svg>
  )
}

function IconePressePapiers() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="6" y="4" width="12" height="17" rx="2" />
      <path d="M9 4.5V3h6v1.5" />
      <path d="M9 11h6M9 15h4" />
    </svg>
  )
}

function IconeCompetences() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3l8 4.5-8 4.5-8-4.5L12 3z" />
      <path d="M4 12l8 4.5 8-4.5" />
      <path d="M4 16.5L12 21l8-4.5" />
    </svg>
  )
}

function IconeContexte() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 19V5" />
      <path d="M8 19v-8" />
      <path d="M12 19V9" />
      <path d="M16 19v-5" />
      <path d="M20 19V7" />
    </svg>
  )
}

function IconeMode() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 5h16v11H9l-5 4V5z" />
    </svg>
  )
}

type Vue = 'racine' | 'skills' | 'contexte' | 'pressepapiers'

// Formats d'enregistrement préférés : ogg d'abord (lu par `hex transcribe`),
// webm/opus ensuite (Chrome), mp4 en dernier recours. Le tour exige un
// repli honnête si Hex refuse le format (vérification Windows en cours).
const CANDIDATS_AUDIO: Array<{ mime: string; ext: string }> = [
  { mime: 'audio/ogg;codecs=opus', ext: 'ogg' },
  { mime: 'audio/webm;codecs=opus', ext: 'webm' },
  { mime: 'audio/webm', ext: 'webm' },
  { mime: 'audio/mp4', ext: 'mp4' },
]

function choisirAudio(): { mime: string; ext: string } | null {
  if (typeof MediaRecorder === 'undefined') return null
  for (const candidat of CANDIDATS_AUDIO) {
    try {
      if (MediaRecorder.isTypeSupported(candidat.mime)) return candidat
    } catch {
      continue // isTypeSupported capricieux : on passe au suivant
    }
  }
  return null
}

interface SessionVocale {
  rec: MediaRecorder
  morceaux: Blob[]
  ignorer: boolean
  debut: number
  ext: string
}

// Barre d'enregistrement (dictée style WhatsApp) : remplace la saisie pendant
// l'enregistrement — Annuler jette, Stop insère. Les barres sont décoratives
// (CSS pur) : Hex enregistre, le son ne passe jamais par l'app, on n'a donc
// aucune donnée audio réelle à dessiner (assumption documentée, pas un bug).
function BarreEnregistrement({ debut, surStop, surAnnuler }: {
  debut: number | null
  surStop: () => void
  surAnnuler: () => void
}) {
  const [maintenant, setMaintenant] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setMaintenant(Date.now()), 500)
    return () => clearInterval(id)
  }, [])
  const secondes = Math.max(0, Math.floor((maintenant - (debut ?? maintenant)) / 1000))
  const chrono = `${Math.floor(secondes / 60)}:${String(secondes % 60).padStart(2, '0')}`
  return (
    <div className="barre-enregistrement" role="status" aria-label="Enregistrement en cours">
      <button
        type="button"
        className="bouton-annuler-dictee"
        aria-label="Annuler la dictée"
        title="Jeter l'enregistrement (irrécupérable)"
        onClick={surAnnuler}
      >
        ✕
      </button>
      <div className="onde-dictee" aria-hidden="true">
        {Array.from({ length: 24 }, (_, i) => (
          <span key={i} style={{ animationDelay: `${(i % 8) * 0.12}s` }} />
        ))}
      </div>
      <span className="chrono-dictee">{chrono}</span>
      <button
        type="button"
        className="bouton-stop-dictee"
        aria-label="Arrêter la dictée"
        title="Arrêter et insérer la transcription"
        onClick={surStop}
      >
        <span className="carre-stop" aria-hidden="true" />
      </button>
    </div>
  )
}

type PlusMenuProps = Pick<
  BarreSaisieProps,
  | 'webSearch' | 'surWebSearch' | 'contexteTaille' | 'surContexteTaille'
  | 'surChoisirFichiers' | 'surPressePapiers' | 'skillsDispo' | 'skillsActifs'
  | 'surSkills' | 'permission' | 'surPermission' | 'modeAgent' | 'surModeAgent'
  | 'raisonnement' | 'surRaisonnement' | 'enAccueil'
>

function PlusMenu(props: PlusMenuProps) {
  const {
    webSearch, surWebSearch, contexteTaille, surContexteTaille, surChoisirFichiers,
    surPressePapiers, skillsDispo, skillsActifs, surSkills, permission,
    surPermission, modeAgent = 'agent', surModeAgent, raisonnement, surRaisonnement,
    enAccueil = false,
  } = props
  const [ouvert, setOuvert] = useState(false)
  const [vue, setVue] = useState<Vue>('racine')
  const zone = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!ouvert) return
    const dehors = (e: MouseEvent) => {
      if (!zone.current?.contains(e.target as Node)) {
        setOuvert(false)
        setVue('racine')
      }
    }
    const clavier = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOuvert(false)
        setVue('racine')
      }
    }
    document.addEventListener('mousedown', dehors)
    document.addEventListener('keydown', clavier)
    return () => {
      document.removeEventListener('mousedown', dehors)
      document.removeEventListener('keydown', clavier)
    }
  }, [ouvert])

  // Sélecteur Windows (Go) : les fichiers gardent leur chemin complet, que
  // l'agent peut ouvrir (un <input type=file> ne donne que le nom).
  function choisirFichiers() {
    setOuvert(false)
    setVue('racine')
    surChoisirFichiers()
  }

  function pressePapiers(consigne: string) {
    setOuvert(false)
    setVue('racine')
    surPressePapiers(consigne)
  }

  function basculerSkill(nom: string) {
    surSkills(skillsActifs.includes(nom) ? skillsActifs.filter((s) => s !== nom) : [...skillsActifs, nom])
  }

  return (
    <div className="zone-plus" ref={zone}>
      <button
        type="button"
        className="bouton-plus"
        aria-label="Ajouter"
        aria-haspopup="menu"
        aria-expanded={ouvert}
        title={ouvert ? 'Fermer le menu' : 'Ajouter'}
        onClick={() => {
          setOuvert((o) => !o)
          setVue('racine')
        }}
      >
        {ouvert ? '×' : '+'}
      </button>
      {ouvert && (
        <div className="menu-plus" role="menu" aria-label="Ajouter">
          {vue === 'racine' && (
            <>
              <button type="button" role="menuitem" className="menu-entree" onClick={choisirFichiers}>
                <span className="menu-libelle"><IconeImport /> Importer des fichiers</span>
              </button>
              <button type="button" role="menuitem" className="menu-entree" onClick={() => setVue('pressepapiers')}>
                <span className="menu-libelle"><IconePressePapiers /> Presse-papiers</span>
                <span className="valeur">›</span>
              </button>
              <hr className="menu-separateur" />
              <button type="button" role="menuitem" className="menu-entree" onClick={() => surWebSearch(!webSearch)}>
                <span className="menu-libelle">
                  {webSearch ? <IconeGlobe /> : <IconeGlobeBarre />} Recherche web
                </span>
                <span className="valeur">{webSearch ? 'activée' : 'désactivée'}</span>
              </button>
              <button type="button" role="menuitem" className="menu-entree" onClick={surPermission}>
                <span className="menu-libelle"><IconeBouclier /> Permission</span>
                <span className="valeur">{libellePermission(permission)}</span>
              </button>
              <button
                type="button"
                role="menuitem"
                className="menu-entree"
                disabled={!raisonnement?.disponible}
                title={raisonnement?.titre}
                onClick={() => {
                  if (!raisonnement?.disponible) return
                  surRaisonnement?.()
                  setOuvert(false)
                  setVue('racine')
                }}
              >
                <span className="menu-libelle"><IconeCerveau /> Raisonnement</span>
                <span className="valeur">
                  {raisonnement?.disponible
                    ? (raisonnement.actif ? 'activé' : 'désactivé')
                    : (raisonnement?.titre ?? 'indisponible')}
                </span>
              </button>
              {!enAccueil && (
                <button
                  type="button"
                  role="menuitem"
                  className="menu-entree"
                  onClick={() => surModeAgent?.(modeAgent === 'chat' ? 'agent' : 'chat')}
                >
                  <span className="menu-libelle"><IconeMode /> Chat | Agent</span>
                  <span className="valeur">{modeAgent === 'chat' ? 'Chat' : 'Agent'}</span>
                </button>
              )}
              <button type="button" role="menuitem" className="menu-entree" onClick={() => setVue('skills')}>
                <span className="menu-libelle"><IconeCompetences /> Compétences</span>
                <span className="valeur">{skillsActifs.length > 0 ? `${skillsActifs.length} ›` : '›'}</span>
              </button>
              <button type="button" role="menuitem" className="menu-entree" onClick={() => setVue('contexte')}>
                <span className="menu-libelle"><IconeContexte /> Contexte</span>
                <span className="valeur">{contexteTaille ?? 'auto'} ›</span>
              </button>
            </>
          )}
          {vue === 'skills' && (
            <>
              <button type="button" className="menu-entree retour" onClick={() => setVue('racine')}>‹ Compétences</button>
              <hr className="menu-separateur" />
              {skillsDispo.length === 0 ? (
                <p className="menu-vide">Aucune compétence disponible pour l’instant.</p>
              ) : (
                skillsDispo.map((nom) => (
                  <button key={nom} type="button" className="menu-entree" onClick={() => basculerSkill(nom)}>
                    <span>{nom}</span>
                    <span className="valeur">{skillsActifs.includes(nom) ? '✓' : ''}</span>
                  </button>
                ))
              )}
            </>
          )}
          {vue === 'pressepapiers' && (
            <>
              <button type="button" className="menu-entree retour" onClick={() => setVue('racine')}>‹ Presse-papiers</button>
              <hr className="menu-separateur" />
              <p className="menu-vide">Texte ou capture copié(e) : que faut-il en faire ?</p>
              {CONSIGNES_PRESSE_PAPIERS.map((c) => (
                <button key={c.id} type="button" className="menu-entree" onClick={() => pressePapiers(c.texte)}>
                  <span>{c.libelle}</span>
                </button>
              ))}
            </>
          )}
          {vue === 'contexte' && (
            <>
              <button type="button" className="menu-entree retour" onClick={() => setVue('racine')}>‹ Contexte</button>
              <hr className="menu-separateur" />
              {TAILLES_CONTEXTE.map((taille) => (
                <button
                  key={taille}
                  type="button"
                  className="menu-entree"
                  onClick={() => surContexteTaille(contexteTaille === taille ? null : taille)}
                >
                  <span>{taille}</span>
                  <span className="valeur">{contexteTaille === taille ? '✓' : ''}</span>
                </button>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  )
}

export default function BarreSaisie({
  texte,
  surTexte,
  surEnvoyer,
  enTour,
  surArreter,
  suiteProposee,
  surContinuer,
  file,
  modeles,
  modeleActif,
  surChoisirModele,
  webSearch,
  surWebSearch,
  permission,
  surPermission,
  contexteTaille,
  surContexteTaille,
  fichiers,
  surFichiers,
  surChoisirFichiers,
  surApercuFichier,
  surOuvrirAvec,
  surAfficherDossier,
  surPressePapiers,
  collage,
  surRetirerCollage,
  avis,
  skillsDispo,
  skillsActifs,
  surSkills,
  dicteeDispo,
  surMicroAbsent,
  dicteeEnCours,
  debutDictee,
  erreurDictee,
  modeAudio,
  surDictee,
  surAnnulerDictee,
  surDemarrerVocal,
  surVocal,
  surAnnulerVocal,
  surErreurVocale,
  godmodeAttente = false,
  godmodeActif = false,
  surEchap,
  raisonnement = null,
  surRaisonnement,
  enAccueil = false,
  modeAgent = 'agent',
  surModeAgent,
}: BarreSaisieProps) {
  const champRef = useRef<HTMLTextAreaElement | HTMLInputElement | null>(null)

  function envoyer() {
    if (texte.trim()) surEnvoyer()
  }

  function soumettre(evenement: FormEvent) {
    evenement.preventDefault()
    envoyer()
  }

  // Le champ change de nœud (textarea ↔ mot de passe) : l'utilisateur tape /hajrudin
  // puis son mot de passe sans devoir recliquer.
  const attenteAvant = useRef(godmodeAttente)
  useEffect(() => {
    if (attenteAvant.current === godmodeAttente) return
    attenteAvant.current = godmodeAttente
    champRef.current?.focus()
  }, [godmodeAttente])

  // Indicateur de mode : au changement (Shift+Tab, clic sur le bouclier, menu +),
  // le texte prend la couleur du mode pendant 1,5 s puis redevient discret.
  const [modeEnChange, setModeEnChange] = useState(false)
  const permissionAvant = useRef(permission)
  useEffect(() => {
    if (permissionAvant.current === permission) return
    permissionAvant.current = permission
    setModeEnChange(true)
    const minuteur = window.setTimeout(() => setModeEnChange(false), 1500)
    return () => window.clearTimeout(minuteur)
  }, [permission])

  // Lot 14f : le textarea grandit jusqu'à 8 lignes, puis défile.
  useEffect(() => {
    const el = champRef.current
    if (!(el instanceof HTMLTextAreaElement)) return
    try {
      el.style.height = 'auto'
      const style = window.getComputedStyle(el)
      const ligne = parseFloat(style.lineHeight) || 20
      const max = ligne * 8 + 14
      el.style.height = `${Math.min(el.scrollHeight || ligne, max)}px`
      el.style.overflowY = (el.scrollHeight || 0) > max ? 'auto' : 'hidden'
    } catch {
      // jsdom : hauteurs non calculées — le rendu réel s'en charge.
    }
  }, [texte, godmodeAttente])

  function auChangementModele(evenement: ChangeEvent<HTMLSelectElement>) {
    const index = Number(evenement.target.value)
    if (!Number.isNaN(index)) surChoisirModele(index)
  }

  const indexActif = modeles?.findIndex((m) => m.label === modeleActif) ?? -1
  const valeurSelect = modeles && indexActif >= 0 ? String(indexActif) : ''

  // ── enregistrement vocal (mode_audio vocal) : MediaRecorder du navigateur.
  // En dictee, c'est Hex qui enregistre (pont Go) ; en vocal, c'est le
  // navigateur qui capte et le blob part au pont (EnvoyerVocal) pour que SAM
  // le transcrive lui-même. La barre d'enregistrement est commune aux 2 modes.
  const sessionVocale = useRef<SessionVocale | null>(null)

  async function gererMicro() {
    if (dicteeEnCours) {
      if (modeAudio === 'vocal') {
        const session = sessionVocale.current
        sessionVocale.current = null
        try {
          session?.rec.stop() // onstop → surVocal (envoi), on ignore sinon
        } catch {
          surErreurVocale('arrêt de l’enregistrement impossible')
        }
      } else {
        surDictee()
      }
      return
    }
    if (modeAudio === 'vocal') {
      const choix = choisirAudio()
      if (!choix) {
        surErreurVocale('enregistrement audio indisponible dans ce navigateur')
        return
      }
      let flux: MediaStream
      try {
        flux = await navigator.mediaDevices.getUserMedia({ audio: true })
      } catch {
        surErreurVocale('micro du navigateur refusé ou indisponible')
        return
      }
      const morceaux: Blob[] = []
      const rec = new MediaRecorder(flux, { mimeType: choix.mime })
      const session: SessionVocale = { rec, morceaux, ignorer: false, debut: Date.now(), ext: choix.ext }
      rec.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) morceaux.push(e.data)
      }
      rec.onstop = () => {
        flux.getTracks().forEach((piste) => piste.stop())
        if (session.ignorer) return
        const duree = Math.max(0, Math.round((Date.now() - session.debut) / 1000))
        surVocal(new Blob(morceaux, { type: choix.mime }), session.ext, duree)
      }
      sessionVocale.current = session
      try {
        rec.start()
      } catch {
        surErreurVocale('démarrage de l’enregistrement impossible')
        return
      }
      surDemarrerVocal()
      return
    }
    surDictee()
  }

  function annulerMicro() {
    if (modeAudio === 'vocal') {
      const session = sessionVocale.current
      sessionVocale.current = null
      if (session) {
        session.ignorer = true // onstop ne doit rien envoyer
        try {
          session.rec.stop()
        } catch {
          // Déjà arrêté : tant mieux, rien à libérer.
        }
      }
      surAnnulerVocal()
      return
    }
    surAnnulerDictee()
  }

  // ── autocomplétion slash (lot 4) : « /… » sans espace → menu filtré ──
  const fragmentSlash = /^\//.test(texte) && !/\s/.test(texte) ? texte.slice(1) : null
  const [slashMasque, setSlashMasque] = useState(false) // Échap : menu fermé, texte gardé
  const suggestions =
    fragmentSlash === null || slashMasque ? [] : suggestionsSlash(fragmentSlash)
  const [indexSuggestion, setIndexSuggestion] = useState(0)
  // Position dérivée pendant le rendu (pas d'effet) : reste dans la liste
  // quand elle rétrécit au fil de la frappe.
  const positionSuggestion = suggestions.length === 0 ? 0 : indexSuggestion % suggestions.length

  function auTexte(valeur: string) {
    surTexte(valeur)
    setSlashMasque(false)
    setIndexSuggestion(0)
  }

  function auClavier(evenement: ClavierReact<HTMLInputElement | HTMLTextAreaElement>) {
    // Entrée pendant une composition (IME) : rien (le texte se compose).
    if (evenement.nativeEvent?.isComposing) return
    // Maj+Tab : cycle Plan → Build → Auto, même action que le clic sur le
    // bouclier. Avant le menu / : marche aussi menu ouvert. Touche maintenue
    // (repeat) : événement avalé, aucun cycle en plus. Godmode (champ mot de
    // passe) : comportement normal, pas d'interception.
    if (evenement.key === 'Tab' && evenement.shiftKey && !godmodeAttente) {
      evenement.preventDefault()
      if (!evenement.repeat) surPermission()
      return
    }
    if (evenement.key === 'Escape' && godmodeAttente) {
      surEchap?.()
      return
    }
    // Le menu / garde la priorité sur Entrée et les flèches.
    if (suggestions.length > 0) {
      if (evenement.key === 'ArrowDown') {
        evenement.preventDefault()
        setIndexSuggestion((i) => (i + 1) % suggestions.length)
      } else if (evenement.key === 'ArrowUp') {
        evenement.preventDefault()
        setIndexSuggestion((i) => (i - 1 + suggestions.length) % suggestions.length)
      } else if (evenement.key === 'Enter') {
        const choisie = suggestions[positionSuggestion]
        if (choisie) {
          evenement.preventDefault()
          auTexte(`/${choisie.nom} `)
        }
      } else if (evenement.key === 'Escape') {
        evenement.preventDefault()
        setSlashMasque(true)
      }
      return
    }
    // Entrée envoie — aussi pendant un tour (le message part en file
    // d'attente), comme aujourd'hui. Maj+Entrée = nouvelle ligne.
    if (evenement.key === 'Enter' && !evenement.shiftKey) {
      evenement.preventDefault()
      envoyer()
    }
  }

  const aEnvoyer = texte.trim().length > 0 || fichiers.length > 0 || collage !== null
  const classeChamp = `champ-message champ-message-saisie${godmodeAttente || godmodeActif ? ' godmode-actif' : ''}`

  return (
    <div className="barre-zone">
      {suiteProposee && (
        <div className="suite-proposition" role="status">
          <span>SAM propose de continuer cette tâche.</span>
          <button type="button" className="bouton-continuer" onClick={() => surContinuer(true)}>
            Oui, continuer
          </button>
          <button type="button" onClick={() => surContinuer(false)}>
            Non, arrêter
          </button>
        </div>
      )}
      {file > 0 && (
        <div className="badge-file" role="status">
          {file} en file
        </div>
      )}
      {suggestions.length > 0 && (
        <div className="menu-plus menu-slash" role="listbox" aria-label="Commandes">
          {suggestions.map((suggestion, index) => (
            <button
              key={suggestion.nom}
              type="button"
              role="option"
              aria-selected={index === positionSuggestion}
              className={`menu-entree${index === positionSuggestion ? ' actif' : ''}`}
              onMouseDown={(e) => {
                // mousedown (avant le blur) : complète sans envoyer
                e.preventDefault()
                auTexte(`/${suggestion.nom} `)
              }}
              onMouseEnter={() => setIndexSuggestion(index)}
            >
              <span>/{suggestion.nom}</span>
              <span className="valeur">{suggestion.description}</span>
            </button>
          ))}
        </div>
      )}
      {fichiers.length > 0 && (
        <div className="pieces-jointes" aria-label="Fichiers joints">
          {fichiers.map((f, i) => (
            <PieceFichier
              key={`${f.chemin ?? f.nom}-${i}`}
              fichier={f}
              variante="barre"
              surRetirer={() => surFichiers(fichiers.filter((_, j) => j !== i))}
              surApercu={surApercuFichier}
              surOuvrirAvec={surOuvrirAvec}
              surAfficherDossier={surAfficherDossier}
            />
          ))}
        </div>
      )}
      {(skillsActifs.length > 0 || collage !== null) && (
        <div className="puces">
          {collage !== null && (
            <span className="puce" title={collage.texte.slice(0, 400)}>
              Texte copié · {collage.texte.split('\n').length} ligne(s){collage.tronque ? ' (coupé)' : ''}
              <button type="button" aria-label="Retirer le texte copié" onClick={surRetirerCollage}>
                ✕
              </button>
            </span>
          )}
          {skillsActifs.map((s) => (
            <span key={s} className="puce">
              {s}
              <button type="button" aria-label={`Désactiver ${s}`} onClick={() => surSkills(skillsActifs.filter((x) => x !== s))}>
                ✕
              </button>
            </span>
          ))}
        </div>
      )}
      <div className="ligne-mode">
        <div
          className={`indicateur-mode ${permission}${modeEnChange ? ' en-change' : ''}`}
          role="status"
        >
          <span className="point-mode" aria-hidden="true" />
          <span>{`Mode ${libellePermission(permission)}${godmodeActif ? ' · Godmode' : ''}`}</span>
        </div>
        <div className="modes-barre" role="group" aria-label="Mode de conversation">
          <button
            type="button"
            className="mode-barre"
            aria-pressed={modeAgent === 'chat'}
            onClick={() => surModeAgent?.('chat')}
          >
            Chat
          </button>
          <span className="mode-barre-sep" aria-hidden="true">|</span>
          <button
            type="button"
            className="mode-barre"
            aria-pressed={modeAgent !== 'chat'}
            onClick={() => surModeAgent?.('agent')}
          >
            Agent
          </button>
        </div>
      </div>
      {dicteeEnCours ? (
        <BarreEnregistrement debut={debutDictee} surStop={gererMicro} surAnnuler={annulerMicro} />
      ) : (
      <form className="barre-saisie" onSubmit={soumettre}>
        <PlusMenu
          webSearch={webSearch}
          surWebSearch={surWebSearch}
          contexteTaille={contexteTaille}
          surContexteTaille={surContexteTaille}
          surChoisirFichiers={surChoisirFichiers}
          surPressePapiers={surPressePapiers}
          skillsDispo={skillsDispo}
          skillsActifs={skillsActifs}
          surSkills={surSkills}
          permission={permission}
          surPermission={surPermission}
          modeAgent={modeAgent}
          surModeAgent={surModeAgent}
          raisonnement={raisonnement}
          surRaisonnement={surRaisonnement}
          enAccueil={enAccueil}
        />
        <button
          type="button"
          className={`bouton-globe${webSearch ? ' actif' : ''}`}
          aria-label={webSearch ? 'Recherche web activée' : 'Recherche web désactivée'}
          aria-pressed={webSearch}
          title={webSearch ? 'Recherche web activée' : 'Recherche web désactivée'}
          onClick={() => surWebSearch(!webSearch)}
        >
          {webSearch ? <IconeGlobe /> : <IconeGlobeBarre />}
        </button>
        <button
          type="button"
          className={`indicateur-bouclier bouton-permission ${permission}`}
          onClick={surPermission}
          aria-label={`Permissions : ${libellePermission(permission)}${godmodeActif ? ' · Godmode actif' : ''}`}
          title={`${PERMISSIONS.find((p) => p.id === permission)?.description ?? libellePermission(permission)}${godmodeActif ? ' · Godmode actif' : ''} (Shift+Tab)`}
        >
          <IconeBouclier />
        </button>
        <button
          type="button"
          className={`bouton-raisonnement${raisonnement?.actif ? ' actif' : ''}`}
          aria-label={raisonnement?.titre ?? 'Raisonnement'}
          aria-pressed={Boolean(raisonnement?.actif)}
          title={raisonnement?.titre ?? 'Raisonnement'}
          disabled={!raisonnement?.disponible}
          onClick={() => surRaisonnement?.()}
        >
          <IconeCerveau />
        </button>
        {godmodeAttente ? (
          <input
            ref={(el) => { champRef.current = el }}
            className={classeChamp}
            aria-label="Message"
            type="password"
            autoComplete="off"
            placeholder="Mot de passe Godmode"
            value={texte}
            onChange={(e) => auTexte(e.target.value)}
            onKeyDown={auClavier}
          />
        ) : (
          <textarea
            ref={(el) => { champRef.current = el }}
            className={classeChamp}
            aria-label="Message"
            rows={1}
            placeholder="Demander à SAM"
            value={texte}
            onChange={(e) => auTexte(e.target.value)}
            onKeyDown={auClavier}
          />
        )}
        <select
          className="select-modele"
          aria-label="Modèle"
          title={modeleActif ?? undefined}
          value={valeurSelect}
          onChange={auChangementModele}
        >
          {modeles === null || modeles.length === 0 ? (
            <option value="">Modèles…</option>
          ) : (
            // Groupage par fournisseur (demande propriétaire) : un optgroup par
            // fournisseur, ordre d'essai des slots conservé dans chaque groupe.
            // Lot 15 : clé fournisseur_id si donnée, IA locales marquées
            // « Sur mon PC ».
            [...new Map(modeles.map((m) => [m.fournisseur_id || m.fournisseur, m])).entries()]
              .map(([cle, premier]) => (
                <optgroup
                  key={cle}
                  label={`${premier.fournisseur.toUpperCase()}${premier.local ? ' · SUR MON PC' : ''}`}
                >
                  {modeles.map((modele, index) => ({ modele, index }))
                    .filter(({ modele }) => (modele.fournisseur_id || modele.fournisseur) === cle)
                    .map(({ modele, index }) => (
                      <option key={`${modele.label}-${index}`} value={String(index)}>
                        {modele.label}
                      </option>
                    ))}
                </optgroup>
              ))
          )}
        </select>
        <button
          type="button"
          className={`bouton-micro${dicteeEnCours ? ' en-cours' : ''}${dicteeDispo ? '' : ' absent'}`}
          aria-label={dicteeEnCours ? 'Arrêter la dictée' : 'Dicter au micro'}
          aria-pressed={dicteeEnCours}
          title={
            dicteeDispo
              ? modeAudio === 'vocal'
                ? 'Enregistrer un vocal — SAM le transcrira lui-même'
                : 'Dicter au micro (Hex) — la transcription s’insère dans la saisie, jamais envoyée directement'
              : 'Il manque Hex, l’outil de dictée. Clique pour l’installer.'
          }
          onClick={dicteeDispo ? gererMicro : surMicroAbsent}
        >
          <IconeMicro />
        </button>
        {enTour ? (
          <button type="button" className="bouton-arreter" onClick={surArreter}>
            Arrêter
          </button>
        ) : aEnvoyer ? (
          <button
            type="submit"
            className="bouton-envoyer"
            disabled={!texte.trim()}
            title={!texte.trim() ? 'Écris ta demande' : undefined}
          >
            Envoyer
          </button>
        ) : null}
      </form>
      )}
      {erreurDictee && (
        <div className="erreur-dictee" role="status">
          Dictée : {erreurDictee}
        </div>
      )}
      {avis && (
        <div className="erreur-dictee" role="status">
          {avis}
        </div>
      )}
    </div>
  )
}
