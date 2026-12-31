// Lot 19-33 : colonne de la clé à molette. Tout ce qui se règle sans quitter
// la discussion : modèle, mémoire, cette discussion, avancé.
import { useEffect, useRef, useState, type ReactNode } from 'react'
import type { Modele } from './panneaux/Modeles'
import type { InfoContexte } from './panneaux/Contexte'
import type { Parametres } from '../parametres'
import {
  ALIAS, LONGUEURS, NOMS_NIVEAUX, SAMAGENT_DEFAUT, choixModeles, fournisseurDe, majAlias, mettreEnTete,
  modeleDeLAlias, niveauAffiche, niveauxProposes, nomFournisseur, nomModele,
  type ModeSam, type ReglageAvance, type ReglagesSession, type Samagent,
} from '../samagent'
import './reglages-sam.css'

const CONTEXTES = [0, 32000, 64000, 128000, 200000]
const SORTIES = [1024, 2048, 4096, 8192, 16384, 32768]
const nombre = (n: number) => n.toLocaleString('fr-FR')

export interface UsageDiscussion {
  tokens: number
  cout: number
}

export interface ResultatCompactage {
  fait: boolean
  avant: number
  apres: number
}

function Segments<T extends string>({ nom, choix, valeur, surChoix }: {
  nom: string
  choix: readonly { id: T; nom: string }[]
  valeur: T
  surChoix: (id: T) => void
}) {
  return (
    <div className="reglages-segments" role="group" aria-label={nom}>
      {choix.map((c) => (
        <button key={c.id} type="button" aria-pressed={c.id === valeur} onClick={() => surChoix(c.id)}>
          {c.nom}
        </button>
      ))}
    </div>
  )
}

function Champ({ nom, note, children }: { nom: string; note?: ReactNode; children: ReactNode }) {
  return (
    <div className="reglages-champ">
      <span className="reglages-nom">{nom}</span>
      {children}
      {note && <p className="reglages-note">{note}</p>}
    </div>
  )
}

export default function ColonneReglages({
  parametres, samagent, mode, modeles, contexte, enTour, compactage, session, usage,
  surSamagent, surSession, surCompacter, surSecours, surFermer,
}: {
  parametres: Parametres
  samagent: Samagent
  mode: ModeSam
  modeles: Modele[] | null
  contexte: InfoContexte | null
  enTour: boolean
  compactage: ResultatCompactage | 'en-cours' | null
  session: ReglagesSession
  usage: UsageDiscussion | null
  surSamagent: (suivant: Samagent) => void
  surSession: (suivant: ReglagesSession) => void
  surCompacter: () => void
  surSecours: () => void // les secours se règlent dans Paramètres
  surFermer: () => void
}) {
  const zone = useRef<HTMLElement | null>(null)
  useEffect(() => zone.current?.focus(), [])
  const [confirmer, setConfirmer] = useState(false)
  const [instructions, setInstructions] = useState(session.instructions ?? '')
  // Autre discussion ouverte pendant que la colonne est là : ses instructions.
  const [vues, setVues] = useState(session.instructions)
  if (vues !== session.instructions) {
    setVues(session.instructions)
    setInstructions(session.instructions ?? '')
  }

  const alias = samagent[mode].choix
  const reglage = samagent[mode][alias]
  const avance = samagent.avance
  const principal = reglage.modeles[0] ?? ''
  const choix = choixModeles(parametres, modeles)
  const fournisseurs = [...new Set(choix.map((c) => c.fournisseur))]
  const duFournisseur = choix.filter((c) => c.fournisseur === fournisseurDe(principal))
  const actif = modeleDeLAlias(reglage, modeles)
  const proposes = niveauxProposes(actif, mode)
  const niveau = niveauAffiche(reglage.reflexion, proposes)
  const reflechit = proposes.length > 0 && niveau !== 'eteinte'
  const temperatureIgnoree = reflechit && /mimo/.test(principal)

  const changerModele = (ref: string) =>
    surSamagent(majAlias(samagent, mode, alias, { modeles: mettreEnTete(reglage.modeles, ref) }))
  const changerAvance = (maj: Partial<ReglageAvance>) =>
    surSamagent({ ...samagent, avance: { ...avance, ...maj } })
  const enregistrerInstructions = () => {
    if (instructions.trim() !== (session.instructions ?? '')) {
      surSession({ ...session, instructions: instructions.trim() })
    }
  }
  const pourcent = Math.min(100, Math.max(0, contexte?.pourcentage ?? 0))

  return (
    <aside className="colonne-reglages" role="dialog" aria-label="Réglages de SAM" tabIndex={-1} ref={zone}>
      <header>
        <h2>Réglages de SAM</h2>
        <span>Mode {mode === 'chat' ? 'Chat' : 'Agent'}</span>
        <button type="button" aria-label="Fermer les réglages de SAM" onClick={surFermer}>✕</button>
      </header>
      <div className="reglages-corps">
        <section aria-label="Modèle">
          <h3>Modèle</h3>
          <Segments
            nom="Alias"
            choix={ALIAS}
            valeur={alias}
            surChoix={(id) => surSamagent({ ...samagent, [mode]: { ...samagent[mode], choix: id } })}
          />
          <div className="reglages-duo">
            <label className="reglages-champ">
              <span className="reglages-nom">Fournisseur</span>
              <select
                value={fournisseurDe(principal)}
                onChange={(e) => {
                  const liste = choix.filter((c) => c.fournisseur === e.target.value)
                  const suivant = liste.find((c) => c.pret) ?? liste[0]
                  if (suivant) changerModele(suivant.ref)
                }}
              >
                {!fournisseurs.includes(fournisseurDe(principal)) && (
                  <option value={fournisseurDe(principal)}>{nomFournisseur(fournisseurDe(principal))} (éteint)</option>
                )}
                {fournisseurs.map((f) => (
                  <option key={f} value={f} disabled={!choix.some((c) => c.fournisseur === f && c.pret)}>
                    {nomFournisseur(f)}{choix.some((c) => c.fournisseur === f && c.pret) ? '' : ' (clé absente)'}
                  </option>
                ))}
              </select>
            </label>
            <label className="reglages-champ">
              <span className="reglages-nom">Modèle de {ALIAS.find((a) => a.id === alias)?.nom}</span>
              <select value={principal} onChange={(e) => changerModele(e.target.value)}>
                {!duFournisseur.some((c) => c.ref === principal) && (
                  <option value={principal}>{nomModele(principal)}</option>
                )}
                {duFournisseur.map((c) => (
                  <option key={c.ref} value={c.ref} disabled={!c.pret && c.ref !== principal}>{c.nom}</option>
                ))}
              </select>
            </label>
          </div>
          <p className="reglages-note">
            {actif?.ref && actif.ref !== principal && (
              <strong>{nomModele(principal)} n'a pas de clé : {nomModele(actif.ref)} répond. </strong>
            )}
            {reglage.modeles.length > 1
              ? `En secours : ${reglage.modeles.slice(1).map(nomModele).join(', puis ')}. `
              : 'Aucun secours. '}
            <button type="button" className="reglages-lien" onClick={surSecours}>Changer les secours</button>
          </p>
          <Champ
            nom="Réflexion"
            note={proposes.length === 0 ? 'Ce modèle n’a pas de réglage de réflexion.'
              : niveau === 'auto' ? 'SAM réfléchit seulement quand la question le demande.' : undefined}
          >
            {proposes.length > 0 && (
              <Segments
                nom="Réflexion"
                choix={proposes.map((id) => ({ id, nom: NOMS_NIVEAUX[id] }))}
                valeur={niveau}
                surChoix={(reflexion) => surSamagent(majAlias(samagent, mode, alias, { reflexion }))}
              />
            )}
          </Champ>
        </section>

        <section aria-label="Mémoire de la discussion">
          <h3>Mémoire de la discussion</h3>
          <div className="reglages-jauge" role="meter" aria-label="Mémoire utilisée" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pourcent}>
            <i style={{ width: `${pourcent}%` }} data-plein={pourcent >= 85 || undefined} />
          </div>
          <p className="reglages-note">
            {contexte ? `${nombre(contexte.utilise)} sur ${nombre(contexte.fenetre)} tokens` : 'Calcul en cours…'}
          </p>
          <label className="reglages-case">
            <input
              type="checkbox"
              checked={avance.compact_auto}
              onChange={(e) => changerAvance({ compact_auto: e.target.checked })}
            />
            Compacter tout seul
          </label>
          {avance.compact_auto ? (
            <label className="reglages-champ">
              <span className="reglages-nom">Quand la mémoire est pleine à {avance.compact_seuil} %</span>
              <input
                type="range" min={30} max={90} step={5}
                value={avance.compact_seuil}
                onChange={(e) => changerAvance({ compact_seuil: Number(e.target.value) })}
              />
            </label>
          ) : (
            <p className="reglages-note">SAM te préviendra quand la mémoire sera presque pleine.</p>
          )}
          <button type="button" className="reglages-action" disabled={enTour || compactage === 'en-cours'} onClick={surCompacter}>
            {compactage === 'en-cours' ? 'Compactage…' : 'Compacter maintenant'}
          </button>
          <p className="reglages-note" role="status">
            {compactage && compactage !== 'en-cours'
              ? compactage.fait
                ? `Fait : ${nombre(compactage.avant)} → ${nombre(compactage.apres)} tokens.`
                : 'Rien à compacter pour le moment.'
              : 'Résume le début de la discussion. Tes messages restent à l’écran, mais SAM peut perdre un détail ancien.'}
          </p>
          <label className="reglages-champ">
            <span className="reglages-nom">Taille du contexte</span>
            <select value={avance.contexte} onChange={(e) => changerAvance({ contexte: Number(e.target.value) })}>
              {CONTEXTES.map((c) => (
                <option key={c} value={c}>{c === 0 ? 'Automatique' : `${nombre(c)} tokens`}</option>
              ))}
            </select>
          </label>
        </section>

        <section aria-label="Cette discussion">
          <h3>Cette discussion</h3>
          <p className="reglages-note">Oublié dans une nouvelle discussion.</p>
          <label className="reglages-champ">
            <span className="reglages-nom">Instructions perso</span>
            <textarea
              rows={3}
              maxLength={4000}
              placeholder="Par exemple : mon serveur est sous Debian 12"
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              onBlur={enregistrerInstructions}
            />
          </label>
          <Champ nom="Longueur des réponses">
            <Segments
              nom="Longueur des réponses"
              choix={LONGUEURS}
              valeur={session.longueur ?? 'normale'}
              surChoix={(longueur) => surSession({ ...session, instructions: instructions.trim(), longueur })}
            />
          </Champ>
          {usage && (
            <p className="reglages-note">
              Utilisé : {nombre(usage.tokens)} tokens, environ {usage.cout.toLocaleString('fr-FR', { maximumFractionDigits: 4 })} $
            </p>
          )}
        </section>

        <details>
          <summary>Avancé</summary>
          <label className="reglages-champ">
            <span className="reglages-nom">Tokens max par réponse</span>
            <select value={avance.sortie_max} onChange={(e) => changerAvance({ sortie_max: Number(e.target.value) })}>
              {[...new Set([...SORTIES, avance.sortie_max])].sort((a, b) => a - b).map((s) => (
                <option key={s} value={s}>{nombre(s)}</option>
              ))}
            </select>
          </label>
          {avance.sortie_max < 4096 && (
            <p className="reglages-note alerte">
              {reflechit ? 'Les pensées comptent dedans : la réponse risque d’être coupée.' : 'Une longue réponse sera coupée.'}
            </p>
          )}
          <label className="reglages-case">
            <input
              type="checkbox"
              checked={avance.temperature === null}
              disabled={temperatureIgnoree}
              onChange={(e) => changerAvance({ temperature: e.target.checked ? null : 0.2 })}
            />
            Température automatique
          </label>
          {avance.temperature !== null && (
            <label className="reglages-champ">
              <span className="reglages-nom">
                Température : {avance.temperature.toLocaleString('fr-FR')} (bas = précis, haut = créatif)
              </span>
              <input
                type="range" min={0} max={1.5} step={0.1}
                value={avance.temperature}
                disabled={temperatureIgnoree}
                onChange={(e) => changerAvance({ temperature: Number(e.target.value) })}
              />
            </label>
          )}
          {temperatureIgnoree && (
            <p className="reglages-note">{nomModele(principal)} ignore la température quand il réfléchit.</p>
          )}
        </details>
      </div>
      <footer>
        {confirmer ? (
          <>
            <span>Modèles, réflexion et avancé du mode {mode === 'chat' ? 'Chat' : 'Agent'} ?</span>
            <button
              type="button"
              onClick={() => {
                setConfirmer(false)
                surSamagent({ ...samagent, [mode]: SAMAGENT_DEFAUT[mode], avance: SAMAGENT_DEFAUT.avance })
              }}
            >
              Oui, remettre
            </button>
            <button type="button" onClick={() => setConfirmer(false)}>Annuler</button>
          </>
        ) : (
          <button type="button" onClick={() => setConfirmer(true)}>Remettre par défaut</button>
        )}
      </footer>
    </aside>
  )
}
