// Lot 19-51 : Paramètres > Agents — une section à part de « Agent ».
// En haut : agents allumés, mode Chat, monnaie des prix, lien vers la
// liste des sites fournisseurs existante (Paramètres > Documents).
// Pour chacun des 10 agents : allumé, nom, « Quand l'appeler »,
// instructions, sources, longueur du résumé, modèle, retour à
// l'original avec confirmation. Seuls les changements sont gardés
// (parametres.ts, miroir de src/agents_reglages.py) ; une valeur
// fausse reprend son défaut. La sécurité ne dépend pas des
// instructions : les agents lisent et cherchent seulement.
import { useState } from 'react'
import {
  AGENTS_LIMITES_DEFAUT, SOURCES_AGENT, appliquerReglageAgents,
  resoudreAgents, revenirOriginalAgents,
  type AgentReglage, type AgentsLimites, type ChampAgent,
  type Parametres, type SectionParametres, type SourceAgentReglage,
} from '../../parametres'
import type { Modele } from './Modeles'
import OngletsVolet, { demanderOnglet } from './OngletsVolet'

interface Props {
  parametres: Parametres
  surParametre: (cle: string, valeur: unknown) => void
  modeles: Modele[] | null
  surSection: (section: SectionParametres) => void
}

function Note({ children }: { children: string }) {
  return <p className="parametres-note">{children}</p>
}

// Champ texte : on enregistre en quittant le champ (pas à chaque
// lettre) ; une valeur fausse est dite et rien n'est enregistré.
function ChampTexte({ id, label, valeur, maxi, lignes, surValider }: {
  id: string
  label: string
  valeur: string
  maxi: number
  lignes?: number
  surValider: (valeur: string) => boolean
}) {
  const [texte, setTexte] = useState(valeur)
  const [erreur, setErreur] = useState('')
  const valider = () => {
    if (texte.trim() === valeur) {
      setTexte(valeur)
      setErreur('')
      return
    }
    if (surValider(texte)) setErreur('')
    else setErreur(`Valeur refusée : ${maxi} caractères au plus, et pas vide. L'ancienne valeur reste.`)
  }
  const commun = {
    id,
    value: texte,
    maxLength: maxi + 200,
    onChange: (e: { target: { value: string } }) => setTexte(e.target.value),
    onBlur: valider,
  }
  return (
    <div className="parametres-champ">
      <label className="parametres-label" htmlFor={id}>{label}</label>
      {lignes
        ? <textarea {...commun} rows={lignes} />
        : <input {...commun} type="text" />}
      {erreur && <p className="agents-reglage-erreur" role="alert">{erreur}</p>}
    </div>
  )
}

function ChampNombre({ id, label, valeur, min, max, surValider }: {
  id: string
  label: string
  valeur: number
  min: number
  max: number
  surValider: (valeur: number) => boolean
}) {
  const [texte, setTexte] = useState(String(valeur))
  const [erreur, setErreur] = useState('')
  const valider = () => {
    const nombre = Number(texte)
    if (nombre === valeur) {
      setErreur('')
      return
    }
    if (Number.isInteger(nombre) && surValider(nombre)) setErreur('')
    else setErreur(`Valeur refusée : entre ${min} et ${max}. L'ancienne valeur reste.`)
  }
  return (
    <div className="parametres-champ">
      <label className="parametres-label" htmlFor={id}>{label}</label>
      <input
        id={id}
        type="number"
        min={min}
        max={max}
        value={texte}
        onChange={(e) => setTexte(e.target.value)}
        onBlur={valider}
      />
      {erreur && <p className="agents-reglage-erreur" role="alert">{erreur}</p>}
    </div>
  )
}

function ReglageAgent({ agent, modifies, limites, modeles, surChamp, surRetour }: {
  agent: AgentReglage
  modifies: ChampAgent[]
  limites: AgentsLimites
  modeles: Modele[] | null
  surChamp: (champ: ChampAgent, valeur: unknown) => boolean
  surRetour: () => void
}) {
  const [ouvert, setOuvert] = useState(false)
  const [confirme, setConfirme] = useState(false)
  const corpsId = `agents-reglage-${agent.id}`
  const refs = [...new Set((modeles ?? []).map((m) => m.ref).filter(Boolean))] as string[]
  const etiquetteModele = (ref: string) => {
    const modele = (modeles ?? []).find((m) => m.ref === ref)
    return modele ? `${modele.label} · ${modele.fournisseur}` : ref
  }
  const basculerSource = (source: SourceAgentReglage, cochee: boolean) => {
    const sources = cochee
      ? [...agent.sources, source]
      : agent.sources.filter((s) => s !== source)
    surChamp('sources', SOURCES_AGENT.map((s) => s.id).filter((id) => sources.includes(id)))
  }
  return (
    <div className="agents-reglage">
      <div className="agents-reglage-tete">
        <button
          type="button"
          className="agents-reglage-ouvrir"
          aria-expanded={ouvert}
          aria-controls={corpsId}
          onClick={() => setOuvert((o) => !o)}
        >
          {ouvert ? '▾' : '▸'} {agent.nom}
        </button>
        {modifies.length > 0 && <span className="agents-reglage-modifie">modifié</span>}
        <button
          type="button"
          className="parametres-bascule"
          aria-pressed={agent.actif}
          aria-label={`${agent.nom} allumé`}
          onClick={() => surChamp('actif', !agent.actif)}
        >
          Allumé
        </button>
      </div>
      {ouvert && (
        <div className="agents-reglage-corps" id={corpsId}>
          <ChampTexte
            key={`nom-${agent.nom}`}
            id={`${corpsId}-nom`}
            label="Nom"
            valeur={agent.nom}
            maxi={limites.nom}
            surValider={(v) => surChamp('nom', v)}
          />
          <ChampTexte
            key={`quand-${agent.quand}`}
            id={`${corpsId}-quand`}
            label="Quand l’appeler"
            valeur={agent.quand}
            maxi={limites.quand}
            surValider={(v) => surChamp('quand', v)}
          />
          <ChampTexte
            key={`instructions-${agent.instructions.length}-${agent.instructions.slice(0, 40)}`}
            id={`${corpsId}-instructions`}
            label="Instructions"
            valeur={agent.instructions}
            maxi={limites.instructions}
            lignes={10}
            surValider={(v) => surChamp('instructions', v)}
          />
          <div className="parametres-champ">
            <span className="parametres-label">Sources</span>
            <div className="agents-sources-reglage">
              {SOURCES_AGENT.map((source) => (
                <label key={source.id}>
                  <input
                    type="checkbox"
                    checked={agent.sources.includes(source.id)}
                    onChange={(e) => basculerSource(source.id, e.target.checked)}
                  />
                  {source.nom}
                </label>
              ))}
            </div>
            {agent.id === 'verificateur' && (
              <Note>
                Le Vérificateur reçoit seulement la question, la réponse prévue et les
                preuves. Sans source, l'outil de calcul reste permis.
              </Note>
            )}
          </div>
          <ChampNombre
            key={`mots-${agent.mots_max}`}
            id={`${corpsId}-mots`}
            label={`Longueur maximale du résumé (mots, ${limites.mots_max_min} à ${limites.mots_max_max})`}
            valeur={agent.mots_max}
            min={limites.mots_max_min}
            max={limites.mots_max_max}
            surValider={(v) => surChamp('mots_max', v)}
          />
          <div className="parametres-champ">
            <label className="parametres-label" htmlFor={`${corpsId}-modele`}>Modèle</label>
            <select
              id={`${corpsId}-modele`}
              value={agent.modele}
              onChange={(e) => surChamp('modele', e.target.value)}
            >
              <option value="automatique">Automatique</option>
              {agent.modele !== 'automatique' && !refs.includes(agent.modele) && (
                <option value={agent.modele}>{agent.modele}</option>
              )}
              {refs.map((ref) => (
                <option key={ref} value={ref}>{etiquetteModele(ref)}</option>
              ))}
            </select>
            <Note>
              Automatique laisse MarexGen choisir. Un modèle choisi passe en premier,
              les autres servent de secours. Un modèle sur ce PC n'est pris que si tu
              le choisis ici.
            </Note>
          </div>
          {modifies.length > 0 && !confirme && (
            <button type="button" onClick={() => setConfirme(true)}>
              Revenir à l’original
            </button>
          )}
          {confirme && (
            <div className="agents-confirmation" role="alertdialog" aria-label="Confirmer le retour à l’original">
              <span>Revenir à l’original pour {agent.nom} ? Tes changements pour cet agent seront effacés.</span>
              <button
                type="button"
                onClick={() => {
                  setConfirme(false)
                  surRetour()
                }}
              >
                Oui, revenir à l’original
              </button>
              <button type="button" onClick={() => setConfirme(false)}>
                Annuler
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export default function ParametresAgents({ parametres, surParametre, modeles, surSection }: Props) {
  const defauts = parametres.agents_defauts
  if (!defauts || !defauts.agents || Object.keys(defauts.agents).length === 0) {
    return (
      <section>
        <h3>Gestion AGENTICS</h3>
        <p className="panneau-vide">Chargement des réglages des agents…</p>
      </section>
    )
  }
  const limites = { ...AGENTS_LIMITES_DEFAUT, ...(parametres.agents_limites ?? {}) }
  const monnaies = parametres.agents_monnaies && parametres.agents_monnaies.length > 0
    ? parametres.agents_monnaies
    : ['XOF']
  const changements = parametres.agents
  const resolus = resoudreAgents(changements, defauts, limites, monnaies)
  const poser = (
    chemin: 'actifs' | 'mode_chat' | 'monnaie' | readonly ['agents', string, ChampAgent],
    valeur: unknown,
  ): boolean => {
    const suivants = appliquerReglageAgents(changements, defauts, chemin, valeur, limites, monnaies)
    const actuels = appliquerReglageAgents(
      changements, defauts, 'actifs', resolus.actifs, limites, monnaies)
    // Changements inchangés : la valeur est fausse (les champs ne
    // valident que ce qui diffère de la valeur en vigueur).
    if (JSON.stringify(suivants) === JSON.stringify(actuels)) return false
    surParametre('agents', suivants)
    return true
  }
  return (
    <section>
      <h3>Gestion AGENTICS</h3>
      <Note>
        SAM est le chef : il peut confier une partie du travail à ces agents, qui
        lisent et cherchent seulement. SAM seul te parle. Changer les instructions
        ne donne aucun pouvoir de plus : un agent ne peut ni écrire, ni envoyer,
        ni acheter, ni lancer quoi que ce soit. Un agent éteint n'est pas proposé
        à SAM et son appel est refusé.
      </Note>
      <div className="parametres-champ">
        <button
          type="button"
          className="parametres-bascule"
          aria-pressed={resolus.actifs}
          onClick={() => poser('actifs', !resolus.actifs)}
        >
          Agents allumés
        </button>
      </div>

      <OngletsVolet
        volet="agents"
        nom="Parties de la gestion des agents"
        onglets={[
          {
            id: 'agents',
            nom: 'Les 10 agents',
            contenu: (
              <>
      <Note>
        Seuls tes changements sont gardés : une mise à jour peut améliorer les
        textes d'origine sans jamais écraser les tiens.
      </Note>

      {resolus.agents.map((agent) => (
        <ReglageAgent
          key={agent.id}
          agent={agent}
          modifies={resolus.modifies[agent.id] ?? []}
          limites={limites}
          modeles={modeles}
          surChamp={(champ, valeur) => poser(['agents', agent.id, champ], valeur)}
          surRetour={() => surParametre(
            'agents',
            revenirOriginalAgents(changements, defauts, agent.id, limites, monnaies),
          )}
        />
      ))}
              </>
            ),
          },
          {
            id: 'reglages',
            nom: 'Réglages',
            contenu: (
              <>
      <div className="parametres-champ">
        <span className="parametres-label">Mode Chat : quand appeler les agents</span>
        <div className="parametres-segments">
          <button
            type="button"
            aria-pressed={resolus.mode_chat === 'necessaire'}
            onClick={() => poser('mode_chat', 'necessaire')}
          >
            Quand c'est nécessaire
          </button>
          <button
            type="button"
            aria-pressed={resolus.mode_chat === 'demande'}
            onClick={() => poser('mode_chat', 'demande')}
          >
            Seulement si je le demande
          </button>
        </div>
      </div>

      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="agents-monnaie">Monnaie des prix</label>
        <select
          id="agents-monnaie"
          value={resolus.monnaie}
          onChange={(e) => poser('monnaie', e.target.value)}
        >
          {monnaies.map((monnaie) => (
            <option key={monnaie} value={monnaie}>
              {monnaie === 'XOF' ? 'FCFA (XOF)' : monnaie}
            </option>
          ))}
        </select>
      </div>

      <div className="parametres-champ">
        <span className="parametres-label">Sites fournisseurs</span>
        <button type="button" onClick={() => {
            demanderOnglet('documents', 'fournisseurs')
            surSection('documents')
          }}>
          Voir les sites fournisseurs
        </button>
        <Note>
          La liste des sites où l'Acheteur cherche les prix est celle de
          Paramètres &gt; Documents &gt; Fournisseurs. Il n'y en a qu'une.
        </Note>
      </div>
              </>
            ),
          },
        ]}
      />
    </section>
  )
}
