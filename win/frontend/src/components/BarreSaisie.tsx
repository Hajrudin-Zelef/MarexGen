// Barre de saisie : menu « + » (fichiers, skills, contexte, recherche web),
// globe recherche web, champ, sélecteur de modèle, Envoyer/Arrêter, prompt
// « continuer ou non » (v2.1) et badge de file d'attente (spec §7.5).
import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ChangeEvent, KeyboardEvent as ClavierReact } from 'react'
import type { Modele } from './panneaux/Modeles'
import { PERMISSIONS, libellePermission } from '../parametres'
import { suggestionsSlash } from '../slash'
import { CONSIGNES_PRESSE_PAPIERS } from '../pieces'
import type { Collage, Fichier } from '../pieces'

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
  surPressePapiers: (consigne: string) => void
  collage: Collage | null
  surRetirerCollage: () => void
  avis: string | null
  skillsDispo: string[]
  skillsActifs: string[]
  surSkills: (skills: string[]) => void
  dicteeDispo: boolean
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
}

function formaterTaille(n: number): string {
  if (n < 1024) return `${n} o`
  if (n < 1048576) return `${Math.round(n / 1024)} Ko`
  return `${(n / 1048576).toFixed(1)} Mo`
}

function IconeGlobe() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18" />
      <path d="M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z" />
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

function PlusMenu(props: Pick<BarreSaisieProps, 'webSearch' | 'surWebSearch' | 'contexteTaille' | 'surContexteTaille' | 'surChoisirFichiers' | 'surPressePapiers' | 'skillsDispo' | 'skillsActifs' | 'surSkills'>) {
  const { webSearch, surWebSearch, contexteTaille, surContexteTaille, surChoisirFichiers, surPressePapiers, skillsDispo, skillsActifs, surSkills } = props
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
        title="Ajouter"
        onClick={() => {
          setOuvert((o) => !o)
          setVue('racine')
        }}
      >
        +
      </button>
      {ouvert && (
        <div className="menu-plus">
          {vue === 'racine' && (
            <>
              <button type="button" className="menu-entree" onClick={choisirFichiers}>
                <span>Ajouter des fichiers…</span>
              </button>
              <button type="button" className="menu-entree" onClick={() => setVue('pressepapiers')}>
                <span>Analyser le presse-papiers</span>
                <span className="valeur">›</span>
              </button>
              <button type="button" className="menu-entree" onClick={() => setVue('skills')}>
                <span>Skills</span>
                <span className="valeur">{skillsActifs.length > 0 ? `${skillsActifs.length} ›` : '›'}</span>
              </button>
              <button type="button" className="menu-entree" onClick={() => setVue('contexte')}>
                <span>Contexte</span>
                <span className="valeur">{contexteTaille ?? 'auto'} ›</span>
              </button>
              <button type="button" className="menu-entree" onClick={() => surWebSearch(!webSearch)}>
                <span>Recherche web</span>
                <span className="valeur">{webSearch ? 'activée ✓' : 'désactivée'}</span>
              </button>
            </>
          )}
          {vue === 'skills' && (
            <>
              <button type="button" className="menu-entree retour" onClick={() => setVue('racine')}>‹ Skills</button>
              <hr className="menu-separateur" />
              {skillsDispo.length === 0 ? (
                <p className="menu-vide">Aucun skill disponible pour l’instant.</p>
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
  surPressePapiers,
  collage,
  surRetirerCollage,
  avis,
  skillsDispo,
  skillsActifs,
  surSkills,
  dicteeDispo,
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
}: BarreSaisieProps) {
  function soumettre(evenement: FormEvent) {
    evenement.preventDefault()
    if (texte.trim()) surEnvoyer()
  }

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

  function auClavier(evenement: ClavierReact<HTMLInputElement>) {
    if (evenement.key === 'Escape' && godmodeAttente) {
      surEchap?.()
      return
    }
    if (suggestions.length === 0) return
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
  }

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
      {(fichiers.length > 0 || skillsActifs.length > 0 || collage !== null) && (
        <div className="puces">
          {collage !== null && (
            <span className="puce" title={collage.texte.slice(0, 400)}>
              Texte copié · {collage.texte.split('\n').length} ligne(s){collage.tronque ? ' (coupé)' : ''}
              <button type="button" aria-label="Retirer le texte copié" onClick={surRetirerCollage}>
                ✕
              </button>
            </span>
          )}
          {fichiers.map((f, i) => (
            <span key={`${f.chemin ?? f.nom}-${i}`} className="puce" title={f.chemin}>
              {f.nom} · {f.dossier ? 'dossier' : formaterTaille(f.taille)}
              <button type="button" aria-label={`Retirer ${f.nom}`} onClick={() => surFichiers(fichiers.filter((_, j) => j !== i))}>
                ✕
              </button>
            </span>
          ))}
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
        />
        <button
          type="button"
          className={`bouton-globe${webSearch ? ' actif' : ''}`}
          aria-label="Recherche web"
          aria-pressed={webSearch}
          title={webSearch ? 'Recherche web activée' : 'Recherche web désactivée'}
          onClick={() => surWebSearch(!webSearch)}
        >
          <IconeGlobe />
        </button>
        <button
          type="button"
          className={`bouton-permission ${permission}`}
          aria-label={`Permissions : ${libellePermission(permission)}`}
          title={`${PERMISSIONS.find((p) => p.id === permission)?.description ?? 'Permissions'} — préparation : consigne active au lot 2`}
          onClick={surPermission}
        >
          <IconeBouclier />
        </button>
        <button
          type="button"
          className={`bouton-micro${dicteeEnCours ? ' en-cours' : ''}`}
          aria-label={dicteeEnCours ? 'Arrêter la dictée' : 'Dicter au micro'}
          aria-pressed={dicteeEnCours}
          title={
            dicteeDispo
              ? modeAudio === 'vocal'
                ? 'Enregistrer un vocal — SAM le transcrira lui-même'
                : 'Dicter au micro (Hex) — la transcription s’insère dans la saisie, jamais envoyée directement'
              : 'Dictée indisponible : installe Hex (voir Paramètres → Agent)'
          }
          disabled={!dicteeDispo}
          onClick={gererMicro}
        >
          <IconeMicro />
        </button>
        <input
          className={`champ-message${godmodeAttente || godmodeActif ? ' godmode-actif' : ''}`}
          aria-label="Message"
          type={godmodeAttente ? 'password' : 'text'}
          placeholder={godmodeAttente ? 'Mot de passe Godmode' : 'Envoyer un message…'}
          value={texte}
          onChange={(e) => auTexte(e.target.value)}
          onKeyDown={auClavier}
        />
        <select className="select-modele" aria-label="Modèle" value={valeurSelect} onChange={auChangementModele}>
          {modeles === null || modeles.length === 0 ? (
            <option value="">Modèles…</option>
          ) : (
            // Groupage par fournisseur (demande propriétaire) : un optgroup par
            // fournisseur, ordre d'essai des slots conservé dans chaque groupe.
            [...new Set(modeles.map((m) => m.fournisseur))].map((fournisseur) => (
              <optgroup key={fournisseur} label={fournisseur.toUpperCase()}>
                {modeles.map((modele, index) => ({ modele, index }))
                  .filter(({ modele }) => modele.fournisseur === fournisseur)
                  .map(({ modele, index }) => (
                    <option key={`${modele.label}-${index}`} value={String(index)}>
                      {modele.label}
                    </option>
                  ))}
              </optgroup>
            ))
          )}
        </select>
        {enTour ? (
          <button type="button" className="bouton-arreter" onClick={surArreter}>
            Arrêter
          </button>
        ) : (
          <button type="submit" className="bouton-envoyer" disabled={!texte.trim()}>
            Envoyer
          </button>
        )}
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
