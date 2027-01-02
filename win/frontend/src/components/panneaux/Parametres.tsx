// Panneau Paramètres — navigation par sections (lots 1–3). Présentationnel :
// la lecture/écriture des réglages et leur application passent par Chat.tsx
// et le pont (settings_get / settings_set, list_models, skills_list).
import type { BrowseStatut, CacheInfo, Competence, Depenses, Parametres, PartageInfo, SectionParametres, StatutDictee } from '../../parametres'
import { useGlissement } from './monpc-effets'
import { MODES_AUDIO, NAVIGATEURS, PALETTES, PERMISSIONS } from '../../parametres'
import type { Modele } from './Modeles'
import { useEffect, useState, useRef } from 'react'
import { app } from '../../wails'
import { correspondRecherche } from '../../listes'
import { abonnerEtatVoix, lire as lireVoix, lireVoixDisponibles, rafraichirVoix, surVoixChangees, type EtatVoix, type GroupesVoix } from '../../voix'
import OngletsVolet from './OngletsVolet'
import ParametresActualites from './ParametresActualites'
import ParametresAgents from './ParametresAgents'
import ParametresMonPC from './ParametresMonPC'
import ParametresPresence from './ParametresPresence'
import ParametresAlertes from './ParametresAlertes'
import ParametresFournisseurs from './ParametresFournisseurs'
import ParametresDocuments from './ParametresDocuments'
import ParametresOutils from './ParametresOutils'
import ParametresModules from './ParametresModules'
import type { EtatModules } from '../../modules'
import ParametresMiseAJour from './ParametresMiseAJour'
import { DonnerLicence, MaLicence } from '../../Licence'
import type { Fichier } from '../../pieces'
import './parametres.css'

interface ParametresProps {
  parametres: Parametres | null
  surParametre: (cle: string, valeur: unknown) => void
  modeles: Modele[] | null
  competences: Competence[] | null
  surBasculerSkill: (nom: string) => void
  depenses: Depenses | null
  coffre: boolean | null
  cache?: CacheInfo | null
  navigateurs: string[] | null
  browse: BrowseStatut | null
  dictee: StatutDictee | null
  partage: PartageInfo | null
  surPartager: () => void
  surArreterPartage: () => void
  section: SectionParametres
  surSection: (section: SectionParametres) => void
  surLireDocument?: (f: Fichier) => void
  // Lot 19-6 : modules au choix (état tenu par Chat, binding Go).
  etatModules?: EtatModules | null
  surEtatModules?: (etat: EtatModules) => void
  modulesEteints?: string[]
}

// Icônes du menu, au trait, comme celles du reste de l'appli.
const TRACES: Record<string, string> = {
  agent: 'M4 5h16v11H11l-4 4v-4H4zM9 10.5h.1M12 10.5h.1M15 10.5h.1',
  agents: 'M9 11.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M2.5 20c0-3.5 2.5-5.5 6.5-5.5s6.5 2 6.5 5.5M16 5a3.3 3.3 0 0 1 0 6.3M18 14.8c2.3.7 3.5 2.5 3.5 5.2',
  competences: 'M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z',
  dictee: 'M12 3.5a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0v-5a3 3 0 0 1 3-3M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21',
  presence: 'M12 20s-7.5-4.4-7.5-10A4.2 4.2 0 0 1 12 7.6 4.2 4.2 0 0 1 19.5 10c0 5.6-7.5 10-7.5 10z',
  documents: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
  actualites: 'M4 5h13v14H6a2 2 0 0 1-2-2zM17 9h3v8a2 2 0 0 1-2 2h-1M7.5 9h6M7.5 12.5h6M7.5 16h3.5',
  alertes: 'M18 9.5a6 6 0 1 0-12 0c0 6-2.5 7-2.5 7h17S18 15.5 18 9.5M10.3 20a2 2 0 0 0 3.4 0',
  monpc: 'M3 4h18v12H3zM12 16v4M8.5 20h7',
  api: 'M8 11.5a4 4 0 1 0 0 8 4 4 0 0 0 0-8M11 12.7 19.5 4M16 7.5l2.5 2.5',
  credit: 'M3 6h18v12H3zM3 10h18M6.5 14.5h4',
  coffre: 'M5.5 11h13v9h-13zM8.5 11V8a3.5 3.5 0 0 1 7 0v3',
  navigateur: 'M12 3.5a8.5 8.5 0 1 1 0 17 8.5 8.5 0 0 1 0-17M3.5 12h17M12 3.5c5 5 5 12 0 17M12 3.5c-5 5-5 12 0 17',
  recherche: 'M10.5 4a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13M15.5 15.5 20 20',
  connecteurs: 'M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4',
  remote: 'M7.5 3h9v18h-9zM11 18h2',
  apparence: 'M12 3.5a8.5 8.5 0 1 0 0 17c1.5 0 2-1 1.5-2.2-.6-1.5.4-2.8 2-2.8h2c1.8 0 3-1.3 3-3.3 0-4.8-3.8-8.7-8.5-8.7M7.8 12h.1M9.8 8h.1M14.2 8h.1',
  modules: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
  outils: 'M14.5 6.5a4 4 0 0 1 5.2-1.2l-2.6 2.6 2 2 2.6-2.6a4 4 0 0 1-5.4 4.9L9 19.5a2.1 2.1 0 0 1-3-3l7.3-7.3a4 4 0 0 1 1.2-2.7',
  licence: 'M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6zM9 11.5l2.2 2.2L15 10',
  'mises-a-jour': 'M12 4v10M8 10.5l4 4 4-4M5 19h14',
  faq: 'M12 3.5a8.5 8.5 0 1 1 0 17 8.5 8.5 0 0 1 0-17M9.7 9.7a2.4 2.4 0 1 1 3.5 2.1c-.8.4-1.2.9-1.2 1.8M12 16.6v.1',
  'donner-licence': 'M4 9h16v11H4zM3 6h18v3H3zM12 6v14M12 6c-4 0-5-3-3-3s3 3 3 3 1-3 3-3 1 3-3 3',
}

// Lot 19-53 : le menu rangé par groupes, chaque volet à un seul endroit.
type Section = { id: SectionParametres; nom: string }
const GROUPES: Array<{ nom: string; sections: Section[] }> = [
  {
    nom: 'SAM',
    sections: [
      { id: 'agent', nom: 'Agent' },
      { id: 'agents', nom: 'Gestion AGENTICS' },
      { id: 'competences', nom: 'Compétences' },
      { id: 'dictee', nom: 'Voix' },
      { id: 'presence', nom: 'Présence' },
    ],
  },
  {
    nom: 'Travail',
    sections: [
      { id: 'documents', nom: 'Documents' },
      { id: 'actualites', nom: 'Actualités' },
      { id: 'alertes', nom: 'Alertes' },
      { id: 'monpc', nom: 'Mon PC' },
    ],
  },
  {
    nom: 'Connexions',
    sections: [
      { id: 'api', nom: 'API et Modèles' },
      { id: 'credit', nom: 'Crédit API' },
      { id: 'coffre', nom: 'Coffre' },
      { id: 'navigateur', nom: 'Navigateur' },
      { id: 'recherche', nom: 'Recherche web' },
      { id: 'connecteurs', nom: 'Connecteurs' },
      { id: 'remote', nom: 'Remote' },
    ],
  },
  {
    nom: 'Application',
    sections: [
      { id: 'apparence', nom: 'Apparence' },
      { id: 'modules', nom: 'Modules' },
      { id: 'outils', nom: 'Outils' },
      { id: 'licence', nom: 'Ma licence' },
      { id: 'mises-a-jour', nom: 'Mises à jour' },
      { id: 'faq', nom: 'FAQ' },
    ],
  },
]
// Lot 19-3 : « Donner une licence » n'apparaît que si la clé secrète
// du vendeur est sur ce PC (réponse du pont, jamais devinée ici).

function Note({ children }: { children: string }) {
  return <p className="parametres-note">{children}</p>
}

function CacheRecherches({ parametres, cache, surParametre }: {
  parametres: Parametres
  cache: CacheInfo | null
  surParametre: (cle: string, valeur: unknown) => void
}) {
  const [erreur, setErreur] = useState('')
  const actif = parametres.cache_actif ?? true
  const choisir = () => {
    setErreur('')
    void app
      .ChoisirDossierCorpus()
      .then((r) => {
        if (r.erreur) setErreur(r.erreur)
        else if (r.valeur) surParametre('cache_dossier', r.valeur)
      })
      .catch(() => setErreur('sélecteur de dossier indisponible'))
  }
  return (
    <>
      <h4>Cache des recherches</h4>
      <div className="parametres-champ">
        <button
          type="button"
          className="parametres-bascule"
          aria-pressed={actif}
          onClick={() => surParametre('cache_actif', !actif)}
        >
          Garder les recherches en cache
        </button>
        <Note>
          Une recherche déjà faite revient tout de suite : 30 min pour
          l'actualité, les prix et les versions, 7 jours pour le reste.
        </Note>
        {cache && (
          <Note>
            {`${cache.dossier} — ${cache.fichiers} recherche${cache.fichiers > 1 ? 's' : ''}, ${(cache.taille / 1048576).toFixed(1).replace('.', ',')} Mo`}
          </Note>
        )}
        <button type="button" onClick={choisir}>
          Choisir un dossier…
        </button>
        {parametres.cache_dossier && (
          <button type="button" onClick={() => surParametre('cache_dossier', '')}>
            Revenir au défaut
          </button>
        )}
        <button type="button" disabled={!cache?.fichiers} onClick={() => void app.CacheVider()}>
          Vider
        </button>
        {erreur && <Note>{erreur}</Note>}
      </div>
    </>
  )
}

function SamParle({
  parametres,
  surParametre,
}: {
  parametres: Parametres
  surParametre: (cle: string, valeur: unknown) => void
}) {
  const [groupes, setGroupes] = useState<GroupesVoix>({ francaises: [], autres: [], enLigne: [] })
  const [etat, setEtat] = useState<EtatVoix>({ id: null, etat: 'arret', erreur: null })
  useEffect(() => {
    setGroupes(rafraichirVoix())
    const offVoix = surVoixChangees(() => setGroupes(lireVoixDisponibles()))
    const offEtat = abonnerEtatVoix(setEtat)
    return () => {
      offVoix()
      offEtat()
    }
  }, [])
  const voixChoisie = parametres.voix_nom ?? ''
  const vitesse = Number.isFinite(Number(parametres.voix_vitesse)) ? Number(parametres.voix_vitesse) : 1
  const essayer = () => {
    lireVoix('essai', 'Bonjour, je suis SAM.', { voixNom: voixChoisie, vitesse })
  }
  return (
    <>
      <Note>
        Voix locales de Windows : gratuit, sans internet, ton texte reste sur le
        PC. Les voix en ligne envoient le texte à Microsoft.
      </Note>
      <div className="parametres-champ">
        <span className="parametres-label">Voix</span>
        <div className="parametres-voix-liste">
          <button
            type="button"
            className={`parametres-voix-item${voixChoisie === '' ? ' actif' : ''}`}
            aria-pressed={voixChoisie === ''}
            onClick={() => surParametre('voix_nom', '')}
          >
            Automatique (voix française)
          </button>
          {groupes.francaises.map((v) => (
            <button
              key={`fr-${v.nom}`}
              type="button"
              className={`parametres-voix-item${voixChoisie === v.nom ? ' actif' : ''}`}
              aria-pressed={voixChoisie === v.nom}
              aria-label={v.nom}
              title={v.lang}
              onClick={() => surParametre('voix_nom', v.nom)}
            >
              {v.nom}
            </button>
          ))}
        </div>
        {groupes.francaises.length === 0 && (
          <div className="parametres-voix-vide">
            <p className="parametres-note">Aucune voix française sur ce PC</p>
            <button type="button" onClick={() => void app.OuvrirReglagesVocaux()}>
              Ajouter une voix
            </button>
          </div>
        )}
      </div>
      {groupes.autres.length > 0 && (
        <div className="parametres-champ">
          <span className="parametres-label">Autres langues</span>
          <div className="parametres-voix-liste">
            {groupes.autres.map((v) => (
              <button
                key={`autre-${v.nom}`}
                type="button"
                className={`parametres-voix-item${voixChoisie === v.nom ? ' actif' : ''}`}
                aria-pressed={voixChoisie === v.nom}
                aria-label={v.nom}
                title={v.lang}
                onClick={() => surParametre('voix_nom', v.nom)}
              >
                {v.nom}
              </button>
            ))}
          </div>
        </div>
      )}
      {groupes.enLigne.length > 0 && (
        <div className="parametres-champ">
          <span className="parametres-label">En ligne</span>
          <Note>Le texte lu est envoyé à Microsoft</Note>
          <div className="parametres-voix-liste">
            {groupes.enLigne.map((v) => (
              <button
                key={`ligne-${v.nom}`}
                type="button"
                className={`parametres-voix-item${voixChoisie === v.nom ? ' actif' : ''}`}
                aria-pressed={voixChoisie === v.nom}
                aria-label={v.nom}
                title={v.lang}
                onClick={() => surParametre('voix_nom', v.nom)}
              >
                {v.nom}
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="voix-vitesse">
          Vitesse
        </label>
        <div className="parametres-vitesse">
          <input
            id="voix-vitesse"
            type="range"
            min={0.7}
            max={1.5}
            step={0.1}
            value={vitesse}
            onChange={(e) => surParametre('voix_vitesse', Number(e.target.value))}
          />
          <span>{vitesse.toFixed(1).replace('.', ',')}×</span>
        </div>
      </div>
      <div className="parametres-champ">
        <button
          type="button"
          className="parametres-bascule"
          aria-pressed={parametres.voix_auto === true}
          onClick={() => surParametre('voix_auto', !(parametres.voix_auto === true))}
        >
          Lire les réponses à voix haute
        </button>
        <Note>Désactivé par défaut : SAM lit chaque réponse à la fin du tour.</Note>
      </div>
      <RaccourciParler />
      <div className="parametres-champ">
        <button
          type="button"
          className="parametres-bascule"
          aria-pressed={parametres.voix_continuer !== false}
          onClick={() => surParametre('voix_continuer', parametres.voix_continuer === false)}
        >
          Continuer la conversation
        </button>
        <Note>Après une réponse lue à voix haute, SAM réécoute 8 secondes.</Note>
      </div>
      <div className="parametres-champ">
        <button type="button" onClick={essayer}>
          Essayer
        </button>
        {etat.erreur && <p className="parametres-note" role="status">{etat.erreur}</p>}
      </div>
    </>
  )
}

function ListeCompetences({ competences, actives, surBasculer }: {
  competences: Competence[]
  actives: string[]
  surBasculer: (nom: string) => void
}) {
  const [recherche, setRecherche] = useState('')
  const liste = (choisies: Competence[], vide: string) =>
    choisies.length === 0 ? (
      <p className="panneau-vide">{vide}</p>
    ) : (
      <ul className="competences-liste">
        {choisies.map((competence) => {
          const actif = actives.includes(competence.nom)
          return (
            <li key={competence.nom}>
              <span className="item-texte">{competence.nom}</span>
              <span className="detail-contexte">{competence.description}</span>
              <button
                type="button"
                aria-pressed={actif}
                aria-label={`${actif ? 'Désactiver' : 'Activer'} ${competence.nom}`}
                onClick={() => surBasculer(competence.nom)}
              >
                {actif ? '✓' : 'Activer'}
              </button>
            </li>
          )
        })}
      </ul>
    )
  return (
    <OngletsVolet
      volet="competences"
      nom="Parties des compétences"
      depart={actives.length > 0 ? 'actives' : 'toutes'}
      onglets={[
        {
          id: 'actives',
          nom: 'Actives',
          contenu: liste(
            competences.filter((c) => actives.includes(c.nom)),
            'Aucune compétence active. Choisis-les dans « Toutes ».',
          ),
        },
        {
          id: 'toutes',
          nom: 'Toutes',
          contenu: (
            <>
              <input
                type="search"
                className="volet-recherche"
                aria-label="Rechercher une compétence"
                placeholder="Rechercher…"
                value={recherche}
                onChange={(e) => setRecherche(e.target.value)}
              />
              {liste(
                competences.filter((c) =>
                  correspondRecherche(`${c.nom} ${c.description ?? ''}`, recherche)),
                'Aucune compétence pour cette recherche.',
              )}
            </>
          ),
        },
      ]}
    />
  )
}

export default function Parametres({ parametres, surParametre, modeles, competences, surBasculerSkill, depenses, coffre, cache, navigateurs, browse, dictee, partage, surPartager, surArreterPartage, section, surSection, surLireDocument, etatModules = null, surEtatModules, modulesEteints = [] }: ParametresProps) {
  const menu = useRef<HTMLElement | null>(null)
  useGlissement(menu, section, '.nav-glisse')
  const [vendeurVisible, setVendeurVisible] = useState(false)
  useEffect(() => {
    void app.LicenceVendeurEtat().then((r) => setVendeurVisible(Boolean(r.visible)))
  }, [])
  // Lot 19-6 : onglets des modules éteints absents (Alertes = Agenda).
  const sectionModule: Partial<Record<SectionParametres, string>> = {
    actualites: 'actualites',
    monpc: 'monpc',
    documents: 'documents',
    alertes: 'agenda',
  }
  const groupes = GROUPES.map((g) => ({
    nom: g.nom,
    sections: [
      ...g.sections,
      ...(vendeurVisible && g.nom === 'Application'
        ? [{ id: 'donner-licence' as SectionParametres, nom: 'Donner une licence' }]
        : []),
    ].filter((s) => {
      const module = sectionModule[s.id]
      return !module || !modulesEteints.includes(module)
    }),
  })).filter((g) => g.sections.length > 0)
  if (!parametres) {
    return (
      <div className="contenu-panneau">
        <p className="panneau-vide">Chargement des paramètres…</p>
      </div>
    )
  }

  return (
    <div className="parametres-corps">
      <nav ref={menu} className="parametres-nav" aria-label="Sections des paramètres">
        {groupes.map((g) => (
          <div key={g.nom} className="parametres-nav-groupe" role="group" aria-label={g.nom}>
            {g.sections.map((s) => (
          <button
            key={s.id}
            type="button"
            className={`parametres-nav-item${section === s.id ? ' actif' : ''}`}
            aria-current={section === s.id ? 'page' : undefined}
            onClick={() => surSection(s.id)}
          >
            {section === s.id && <span className="nav-glisse" aria-hidden="true" />}
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d={TRACES[s.id]} /></svg>
            {s.nom}
          </button>
        ))}
          </div>
        ))}
      </nav>

      <div className="parametres-contenu">
        {section === 'apparence' && (
          <section>
            <h3>Apparence</h3>
            <Note>Le thème et la palette s’appliquent immédiatement et sont conservés au prochain lancement.</Note>

            <div className="parametres-champ">
              <span className="parametres-label">Thème</span>
              <div className="parametres-segments">
                <button
                  type="button"
                  aria-pressed={parametres.theme === 'clair'}
                  onClick={() => surParametre('theme', 'clair')}
                >
                  Clair
                </button>
                <button
                  type="button"
                  aria-pressed={parametres.theme === 'sombre'}
                  onClick={() => surParametre('theme', 'sombre')}
                >
                  Sombre
                </button>
              </div>
            </div>

            <div className="parametres-champ">
              <span className="parametres-label">Palette d’accent</span>
              <div className="parametres-palettes">
                {PALETTES.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    className={`parametres-palette${parametres.palette === p.id ? ' actif' : ''}`}
                    style={{ background: p.couleur }}
                    aria-label={p.nom}
                    aria-pressed={parametres.palette === p.id}
                    title={p.nom}
                    onClick={() => surParametre('palette', p.id)}
                  />
                ))}
              </div>
            </div>

            <div className="parametres-champ">
              <label className="parametres-label" htmlFor="param-prenom">Prénom (accueil)</label>
              <input
                id="param-prenom"
                key={parametres.prenom_accueil ?? ''}
                defaultValue={parametres.prenom_accueil ?? ''}
                maxLength={30}
                placeholder="Aucun"
                // Enregistré à la fin de la saisie : le pont retire les espaces
                // de fin, « Jean Paul » deviendrait « JeanPaul » lettre à lettre.
                onBlur={(e) => {
                  const prenom = e.target.value.trim().slice(0, 30)
                  if (prenom !== (parametres.prenom_accueil ?? '')) surParametre('prenom_accueil', prenom)
                }}
                onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur() }}
              />
            </div>
            <div className="parametres-champ">
              <button
                type="button"
                className="parametres-bascule"
                aria-pressed={parametres.fond_halo !== false}
                onClick={() => surParametre('fond_halo', parametres.fond_halo === false)}
              >
                Fond avec halo
              </button>
              <Note>
                Halo de couleur (palette) derrière l’accueil et la
                conversation ; désactivé = fond uni.
              </Note>
            </div>
          </section>
        )}

        {section === 'agent' && (
          <section>
            <h3>Agent</h3>
            <Note>Comment SAM travaille, ce qu’il peut faire seul et ses limites.</Note>
      <OngletsVolet
        volet="agent"
        nom="Parties de Agent"
        onglets={[
          {
            id: 'travail',
            nom: 'Au travail',
            contenu: (
              <>
            <div className="parametres-champ">
              <button
                type="button"
                className="parametres-bascule"
                aria-pressed={parametres.choix_actifs ?? true}
                onClick={() => surParametre('choix_actifs', !(parametres.choix_actifs ?? true))}
              >
                Proposer des réponses en un clic
              </button>
              <Note>
                SAM termine alors sa réponse par une question courte et des
                boutons de réponse (sous la dernière réponse, quand le tour
                est fini) : un clic envoie le texte du bouton.
              </Note>
            </div>
            <div className="parametres-champ">
              <span className="parametres-label">Mode</span>
              <div className="parametres-segments">
                <button
                  type="button"
                  aria-pressed={parametres.mode_agent === 'agent'}
                  onClick={() => surParametre('mode_agent', 'agent')}
                >
                  Agent
                </button>
                <button
                  type="button"
                  aria-pressed={parametres.mode_agent === 'chat'}
                  onClick={() => surParametre('mode_agent', 'chat')}
                >
                  Chat
                </button>
              </div>
            </div>

            <div className="parametres-champ">
              <span className="parametres-label">Permissions</span>
              <div className="parametres-segments vertical">
                {PERMISSIONS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    aria-pressed={parametres.permission === p.id}
                    title={p.description}
                    onClick={() => surParametre('permission', p.id)}
                  >
                    {p.nom}
                  </button>
                ))}
              </div>
              <Note>
                En Auto (mode de départ), SAM travaille tout seul : naviguer,
                créer, ouvrir et cliquer ne demandent rien. Il demande ton
                accord seulement avant de supprimer, modifier un de tes
                fichiers, envoyer ou payer, changer le PC ou une commande
                masquée — « Plus tard » met l’étape de côté. En Plan, il
                consulte et demande avant d’écrire ; en Build, il demande à
                chaque écriture. La navigation vit dans l’onglet Navigateur,
                la voix dans Voix.
              </Note>
            </div>

            <div className="parametres-champ">
              <button
                type="button"
                className="parametres-bascule"
                aria-pressed={parametres.recherche_spontanee !== false}
                onClick={() =>
                  surParametre('recherche_spontanee', parametres.recherche_spontanee === false)}
              >
                SAM cherche pour moi de temps en temps
              </button>
              <Note>
                Quand SAM est libre, il reprend un sujet récent et cherche
                s’il y a du nouveau (2 fois par jour au plus, lecture seule,
                aucune donnée personnelle). Le résultat arrive en carte sur
                l’accueil.
              </Note>
            </div>

            <div className="parametres-champ">
              <button
                type="button"
                className="parametres-bascule"
                aria-pressed={parametres.classeur_actif !== false}
                onClick={() =>
                  surParametre('classeur_actif', parametres.classeur_actif === false)}
              >
                SAM prend des notes
              </button>
              <Note>
                Les fiches restent sur ce PC. Une fiche utile est envoyée au modèle d'IA avec ton message, sauf si elle est privée.
              </Note>
            </div>

            <div className="parametres-champ">
              <span className="parametres-label">Prompt système</span>
              <button
                type="button"
                className="parametres-bascule"
                aria-pressed={parametres.prompt_compact}
                onClick={() => surParametre('prompt_compact', !parametres.prompt_compact)}
              >
                Prompt compact
              </button>
              <Note>
                Compact = souvenirs plafonnés (~800 caractères récents). Décoché =
                souvenirs complets (repli si un cas coince).
              </Note>
            </div>
              </>
            ),
          },
          {
            id: 'garde-fous',
            nom: 'Garde-fous',
            contenu: (
              <>
            <div className="parametres-champ">
              <label className="parametres-label" htmlFor="executions-max">
                Exécutions de code max par tour
              </label>
              <input
                id="executions-max"
                type="number"
                min={1}
                max={150}
                value={parametres.executions_max ?? 150}
                onChange={(e) => surParametre('executions_max', Number(e.target.value))}
              />
            </div>
            <div className="parametres-champ">
              <label className="parametres-label" htmlFor="duree-max-tour">
                Durée max d’un tour (minutes)
              </label>
              <input
                id="duree-max-tour"
                type="number"
                min={1}
                max={120}
                value={Math.round((parametres.duree_max_tour ?? 7200) / 60)}
                onChange={(e) => surParametre('duree_max_tour', Number(e.target.value) * 60)}
              />
            </div>
            <div className="parametres-champ">
              <label className="parametres-label" htmlFor="lignes-apercu">
                Lignes d’aperçu sous les étapes (0–10)
              </label>
              <input
                id="lignes-apercu"
                type="number"
                min={0}
                max={10}
                value={parametres.lignes_apercu ?? 3}
                onChange={(e) => surParametre('lignes_apercu', Number(e.target.value))}
              />
            </div>
              </>
            ),
          },
          {
            id: 'securite',
            nom: 'Sécurité',
            contenu: (
              <>
            <SecuriteGodmode />
              </>
            ),
          },
        ]}
      />
          </section>
        )}

        {section === 'agents' && (
          <ParametresAgents
            parametres={parametres}
            surParametre={surParametre}
            modeles={modeles}
            surSection={surSection}
          />
        )}

        {section === 'recherche' && (
          <section>
            <h3>Recherche web</h3>
            <div className="parametres-champ">
              <span className="parametres-label">Navigateur en direct</span>
              <button
                type="button"
                className="parametres-bascule"
                aria-pressed={parametres.navigateur_direct !== false}
                onClick={() => surParametre('navigateur_direct', !(parametres.navigateur_direct !== false))}
              >
                Voir le navigateur en direct
              </button>
              <Note>
                Quand SAM utilise Browse, tu vois la page bouger dans le chat
                (images en mémoire seulement, jamais envoyées au modèle).
                Éteint : aucun enregistrement n’est lancé.
              </Note>
            </div>
            <div className="parametres-champ">
              <span className="parametres-label">Lecture des pages</span>
              <button
                type="button"
                className="parametres-bascule"
                aria-pressed={parametres.page_sans_fenetre !== false}
                disabled={!parametres.web_defaut}
                title={
                  parametres.web_defaut
                    ? undefined
                    : 'Recherche web désactivée : réactive-la dans Navigateur'
                }
                onClick={() => surParametre('page_sans_fenetre', !(parametres.page_sans_fenetre !== false))}
              >
                Lire les pages sans ouvrir de fenêtre
              </button>
              <Note>
                SAM lit les pages publiques en arrière-plan, sans fenêtre.
                Connecté, paiements, captchas et adresses locales passent
                toujours par le navigateur visible. Éteint : SAM ouvre les
                pages dans le navigateur comme avant.
              </Note>
              {!parametres.web_defaut && (
                <Note>
                  Recherche web désactivée (section Navigateur) : cette
                  option est sans effet tant qu'elle reste éteinte.
                </Note>
              )}
            </div>
            <MoteursRecherche parametres={parametres} surParametre={surParametre} />
            <CacheRecherches parametres={parametres} cache={cache ?? null} surParametre={surParametre} />
          </section>
        )}

        {section === 'navigateur' && (
          <section>
            <h3>Navigateur</h3>
            <Note>
              Comment SAM navigue : recherche web et navigateur visible par
              défaut, vrai navigateur avec tes logins via Browse quand il est
              installé. Ce ne sont que des consignes pour SAM, pas des
              contraintes techniques.
            </Note>

            <div className="parametres-champ">
              <span className="parametres-label">Recherche web</span>
              <button
                type="button"
                className="parametres-bascule"
                aria-pressed={parametres.web_defaut}
                onClick={() => surParametre('web_defaut', !parametres.web_defaut)}
              >
                Recherche web par défaut
              </button>
            </div>

            <div className="parametres-champ">
              <span className="parametres-label">Navigateur</span>
              <Note>
                Chromium = navigateur embarqué (repli sûr, toujours disponible).
                Chrome/Edge = ton navigateur en visible : tu vois la recherche en
                direct. Attention : en visible sur ton profil, SAM voit tes
                sessions connectées.
              </Note>
              <div className="parametres-segments vertical">
                {NAVIGATEURS.map((nav) => {
                  const detecte = nav.id === 'chromium' || (navigateurs?.includes(nav.id) ?? true)
                  return (
                    <button
                      key={nav.id}
                      type="button"
                      aria-pressed={parametres.navigateur === nav.id}
                      disabled={!detecte}
                      title={
                        detecte
                          ? nav.id === 'chromium'
                            ? 'Playwright + navigateur.py, fenêtre visible'
                            : 'Piloté en visible (channel playwright), navigateur.py en repli'
                          : 'Non détecté sur cette machine'
                      }
                      onClick={() => surParametre('navigateur', nav.id)}
                    >
                      {nav.nom}
                      {detecte && navigateurs !== null && nav.id !== 'chromium' ? ' · détecté' : ''}
                      {!detecte ? ' · non installé' : ''}
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="parametres-champ">
              <span className="parametres-label">Browse (vrai navigateur)</span>
              <Note>
                Browse pilote ton vrai navigateur (tes onglets, tes logins,
                tes extensions) : SAM ouvre ses onglets en fond, groupés hors
                de ton chemin. Login, 2FA, paiement, captcha : SAM te passe
                la main dans le navigateur, tu cliques Continuer, il reprend.
              </Note>
              {!browse ? (
                <p className="panneau-vide">Chargement du statut Browse…</p>
              ) : !browse.installe ? (
                <p className="detail-contexte">
                  Browse non installé. Dans PowerShell :{' '}
                  <code>irm https://opencode.ai/browse/install.ps1 | iex</code>{' '}
                  puis extension Chrome et <code>browse pair</code>. Si
                  Windows bloque le binaire (Smart App Control, signature en
                  attente côté Browse) : repli Chromium ci-dessus en attendant.
                </p>
              ) : !browse.relais ? (
                <p className="detail-contexte">
                  Browse installé, relais injoignable — relance ton navigateur
                  (l’extension reconnecte en ~30 s) ou <code>browse restart</code>.
                </p>
              ) : (
                <p className="detail-contexte">
                  Browse installé et relais joignable
                  {browse.navigateurs.length > 0
                    ? ` · ${browse.navigateurs.length} navigateur(s) appairé(s)`
                    : ' · aucun navigateur appairé : ouvre les options de l’extension et entre le code de `browse pair`'}.
                </p>
              )}
            </div>
          </section>
        )}

        {section === 'dictee' && (
          <section>
            <h3>Voix</h3>
            <Note>La voix de SAM, et ta façon de lui parler.</Note>
      <OngletsVolet
        volet="dictee"
        nom="Parties de Voix"
        onglets={[
          {
            id: 'sam',
            nom: 'SAM parle',
            contenu: (
              <>
            <SamParle parametres={parametres} surParametre={surParametre} />
              </>
            ),
          },
          {
            id: 'toi',
            nom: 'Tu parles à SAM',
            contenu: (
              <>
            <Note>
              Parler à SAM : dicte dans la barre (tu relis avant d’envoyer) ou
              envoie un vocal (SAM le transcrit lui-même). Le micro de la barre
              demande d’installer Hex tant qu’il est absent.
            </Note>

            <div className="parametres-champ">
              <span className="parametres-label">Audio</span>
              <div className="parametres-segments">
                {MODES_AUDIO.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    aria-pressed={parametres.mode_audio === m.id}
                    title={m.description}
                    onClick={() => surParametre('mode_audio', m.id)}
                  >
                    {m.nom}
                  </button>
                ))}
              </div>
              <Note>
                Dicter = la transcription s’insère dans la saisie (tu relis avant
                d’envoyer). Vocal = le message audio est envoyé, SAM le transcrit
                lui-même avec Hex pendant son tour.
              </Note>
            </div>

            <div className="parametres-champ">
              <span className="parametres-label">Dictée vocale (Hex)</span>
              <Note>
                Le bouton micro de la barre de saisie dicte via Hex (local, hors-ligne) :
                la transcription s’insère dans la saisie, jamais envoyée directement.
                Choisis un modèle français dans Hex ; la première dictée après
                installation ou mise à jour est lente, c’est normal côté Hex.
              </Note>
              {!dictee ? (
                <p className="panneau-vide">Chargement du statut Hex…</p>
              ) : dictee.disponible ? (
                <p className="detail-contexte">Hex détecté — le micro est actif.</p>
              ) : (
                <>
                  <p className="detail-contexte">
                    Il manque Hex, l’outil gratuit qui écrit ce que tu dis. Télécharge la
                    version Windows, installe-la, puis relance MarexGen : le micro marchera.
                  </p>
                  <button
                    type="button"
                    className="parametres-bascule"
                    onClick={() => void app.OuvrirLien('https://anoma.ly/hex')}
                  >
                    Télécharger Hex
                  </button>
                </>
              )}
            </div>
              </>
            ),
          },
        ]}
      />
          </section>
        )}

        {section === 'api' && (
          <section>
            <h3>API et Modèles</h3>
            <ParametresFournisseurs
              parametres={parametres}
              surParametre={surParametre}
              modeles={modeles}
            />
          </section>
        )}

        {section === 'competences' && (
          <section>
            <h3>Compétences</h3>
            <Note>
              Skills réels de .agent/skills, injectés comme consigne à chaque tour
              quand ils sont cochés.
            </Note>
            {competences === null ? (
              <p className="panneau-vide">Chargement des compétences…</p>
            ) : competences.length === 0 ? (
              <p className="panneau-vide">Aucune compétence trouvée.</p>
            ) : (
              <ListeCompetences
                competences={competences}
                actives={parametres.skills_actifs}
                surBasculer={surBasculerSkill}
              />
            )}
          </section>
        )}

        {section === 'credit' && (
          <section>
            <h3>Crédit API</h3>
            <Note>
              Suivi local des coûts estimés cumulés par le pont depuis son
              lancement (chaque tour additionne son coût, remis à zéro par
              session). Le solde des fournisseurs n’est pas consultable ici.
            </Note>
            {!depenses ? (
              <p className="panneau-vide">Chargement des dépenses…</p>
            ) : (
              <>
                <p className="item-texte">
                  Session :{' '}
                  {depenses.session.toLocaleString('fr-FR', { minimumFractionDigits: 5 })} $
                </p>
                <p className="item-texte">
                  Total : {depenses.total.toLocaleString('fr-FR', { minimumFractionDigits: 5 })} $
                </p>
              </>
            )}
          </section>
        )}

        {section === 'coffre' && (
          <section>
            <h3>Coffre</h3>
            {coffre === null ? (
              <p className="panneau-vide">Vérification du coffre…</p>
            ) : coffre ? (
              <>
                <p className="item-texte">Coffre configuré ✓</p>
                <Note>
                  Les clés ne sont jamais affichées. Pour ajouter un fournisseur,
                  lance setup_coffre.py. Le mot de passe n’est gardé qu’en mémoire,
                  oublié à la déconnexion.
                </Note>
              </>
            ) : (
              <>
                <p className="item-texte">Coffre non configuré.</p>
                <Note>
                  Lance setup_coffre.py pour créer le coffre chiffré (clés API +
                  mot de passe), puis reconnecte-toi.
                </Note>
              </>
            )}
          </section>
        )}

        {section === 'faq' && (
          <section>
            <h3>FAQ</h3>
            <Note>Clique sur une question pour lire la réponse.</Note>
      <OngletsVolet
        volet="faq"
        nom="Parties de la FAQ"
        onglets={[
          {
            id: 'travail',
            nom: 'SAM au travail',
            contenu: (
              <>
            <details className="volet-question">
              <summary>Pourquoi SAM me demande avant d’écrire ?</summary>
            <Note>
              En Auto, SAM ne demande que pour ce qui supprime, modifie un
              de tes fichiers, envoie, engage ou change le PC. La carte dit
              en une phrase ce qui va se passer ; Autoriser, Plus tard
              (étape représentée à la fin) ou Refuser — un refus n’arrête
              pas le reste du travail. En Build, il demande avant tout code
              qui écrit ; en Plan, il propose de passer en Build.
            </Note>
            </details>
            <details className="volet-question">
              <summary>Plan, ça bloque quoi ?</summary>
            <Note>
              En Plan, SAM consulte et lit mais n’écrit rien sans le volet.
              C’est une consigne stricte injectée à chaque tour, pas une sandbox
              système : elle tient dans 99 % des cas, sans garantie matérielle.
            </Note>
            </details>
            <details className="volet-question">
              <summary>Prompt compact, ça change quoi ?</summary>
            <Note>
              Compact = souvenirs plafonnés aux plus récents (~800 caractères).
              Le reste du prompt système est intact. En cas de comportement
              bizarre, décoche pour revenir au complet.
            </Note>
            </details>
            <details className="volet-question">
              <summary>D’où viennent mes souvenirs ?</summary>
            <Note>
              De Mémoire &gt; Mémoire (/memoriser) — relus à chaque tour. Les doublons
              sont refusés, Oublier supprime par numéro.
            </Note>
            </details>
              </>
            ),
          },
          {
            id: 'web',
            nom: 'Web et voix',
            contenu: (
              <>
            <details className="volet-question">
              <summary>Où se passe la recherche web ?</summary>
            <Note>
              SAM a pour consigne d’utiliser le navigateur visible (onglet
              Navigateur) plutôt que du scraping en code — mais ce n’est pas une
              garantie technique : le modèle peut l’ignorer. En cas de recherche
              invisible, signale-le. En visible sur ton profil, SAM voit tes
              sessions connectées.
            </Note>
            </details>
            <details className="volet-question">
              <summary>Où est la voix ?</summary>
            <Note>
              Onglet Voix : SAM parle avec les voix françaises locales de Windows
              (voix, vitesse, essai, lecture automatique) ; Dicter insère la
              transcription dans la saisie (tu relis avant d’envoyer), Vocal
              envoie l’audio et SAM le transcrit lui-même avec Hex pendant son
              tour. Sans Hex, le micro reste désactivé.
            </Note>
            </details>
              </>
            ),
          },
          {
            id: 'depannage',
            nom: 'Dépannage',
            contenu: (
              <>
            <details className="volet-question">
              <summary>Le pont est lent au démarrage ?</summary>
            <Note>
              Normal au premier lancement (imports lourds + antivirus, 10 s et
              plus) : l’app retente ~60 s avant d’échouer. Un crash relance le
              pont et ré-authentifie automatiquement.
            </Note>
            </details>
              </>
            ),
          },
        ]}
      />
          </section>
        )}

        {section === 'actualites' && <ParametresActualites />}

        {section === 'monpc' && <ParametresMonPC />}

        {section === 'presence' && <ParametresPresence />}

        {section === 'alertes' && <ParametresAlertes />}

        {section === 'documents' && (
          <ParametresDocuments surLireDocument={surLireDocument} />
        )}

        {section === 'outils' && <ParametresOutils />}

        {section === 'modules' && (
          <ParametresModules
            etat={etatModules}
            surEtat={(e) => surEtatModules?.(e)}
          />
        )}

        {section === 'licence' && (
          <section>
            <MaLicence />
          </section>
        )}

        {section === 'mises-a-jour' && <ParametresMiseAJour />}

        {section === 'donner-licence' && vendeurVisible && (
          <section>
            <DonnerLicence />
          </section>
        )}

        {section === 'connecteurs' && (
          <section>
            <h3>Connecteurs</h3>
            <Note>
              Browse (vrai navigateur) : statut dans la section Navigateur.
              Autres connecteurs MCP à venir.
            </Note>
          </section>
        )}

        {section === 'remote' && (
          <section>
            <h3>Remote</h3>
            <Note>
              Discute avec SAM depuis ton téléphone : un tunnel chiffré de bout
              en bout expose une page chat minimale. L’URL n’est pas un mot de
              passe — le jeton affiché ci-dessous est le seul secret, recopie-le
              sur ton téléphone. Arrête le partage dès que tu as fini.
            </Note>
            {!partage ? (
              <p className="panneau-vide">Chargement du statut…</p>
            ) : !partage.disponible ? (
              <p className="detail-contexte">
                opentunnel non détecté — partage inactif sur Windows : l’amont
                ne publie aucun binaire Windows (v0.7.0 vérifiée : npm =
                Linux/macOS uniquement, cargo refuse — « Unix platforms only »).
                Code conservé, prêt le jour où il sort.
              </p>
            ) : partage.actif ? (
              <>
                <div className="parametres-champ">
                  <span className="parametres-label">URL publique</span>
                  <p className="detail-contexte"><code>{partage.url}</code></p>
                </div>
                <div className="parametres-champ">
                  <span className="parametres-label">Jeton téléphone</span>
                  <p className="detail-contexte"><code>{partage.jeton}</code></p>
                </div>
                <button type="button" onClick={surArreterPartage}>
                  Arrêter le partage
                </button>
              </>
            ) : (
              <>
                <button type="button" onClick={surPartager}>
                  Partager
                </button>
                {partage.erreur && (
                  <p className="detail-contexte">{partage.erreur}</p>
                )}
              </>
            )}
          </section>
        )}
      </div>
    </div>
  )
}

function SecuriteGodmode() {
  const [nouveau, setNouveau] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [coffre, setCoffre] = useState('')
  const [ancien, setAncien] = useState('')
  const [message, setMessage] = useState('')
  return (
    <div>
      <Note>
        Mot de passe Godmode (12 caractères minimum) : déverrouille /hajrudin.
        Le mot de passe du coffre est exigé ; pour changer, aussi l'ancien.
      </Note>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="godmode-nouveau">Nouveau mot de passe Godmode</label>
        <input id="godmode-nouveau" type="password" value={nouveau} onChange={(e) => setNouveau(e.target.value)} />
      </div>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="godmode-confirmation">Confirmation</label>
        <input id="godmode-confirmation" type="password" value={confirmation} onChange={(e) => setConfirmation(e.target.value)} />
      </div>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="godmode-coffre">Mot de passe du coffre</label>
        <input id="godmode-coffre" type="password" value={coffre} onChange={(e) => setCoffre(e.target.value)} />
      </div>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="godmode-ancien">Ancien mot de passe Godmode (si déjà défini)</label>
        <input id="godmode-ancien" type="password" value={ancien} onChange={(e) => setAncien(e.target.value)} />
      </div>
      <button
        type="button"
        onClick={() => {
          if (nouveau.length < 12) { setMessage('12 caractères minimum'); return }
          if (nouveau !== confirmation) { setMessage('Confirmation différente'); return }
          void app.GodmodeDefinir(nouveau, coffre, ancien)
          setNouveau(''); setConfirmation(''); setCoffre(''); setAncien('')
          setMessage('Demande envoyée au pont')
        }}
      >
        Définir le mot de passe Godmode
      </button>
      {message && <Note>{message}</Note>}
    </div>
  )
}

// Lot 14b : les 9 moteurs de recherche — l'ordre du réglage « moteurs » EST
// l'ordre d'essai de web.py. Un moteur sans clé (SearXNG : sans URL) ne
// peut pas être activé. Une seule implémentation des appels : web.py.
const MOTEURS_NOMS: Record<string, string> = {
  nws: 'NWS', tavily: 'Tavily', exa: 'Exa', brave: 'Brave', you: 'You.com',
  parallel: 'Parallel', oxylabs: 'Oxylabs', searxng: 'SearXNG', jina: 'Jina',
}
const STATUT_MOTEUR: Record<string, string> = {
  ok: 'OK', 'cle-refusee': 'clé refusée', credits: 'crédits épuisés',
  limite: 'limite atteinte', injoignable: 'injoignable',
}
const MISE_DE_COTE: Record<string, string> = {
  limite: 'Mis de côté : limite atteinte (10 min)',
  credits: 'Mis de côté : crédits épuisés (jusqu’à la relance)',
  refus: 'Mis de côté : clé refusée (jusqu’à la relance)',
}
// Une limite de 10 min dépassée n'est plus une mise de côté.
function miseDeCote(etat?: { cause?: string; fin?: number }): string {
  if (!etat?.cause) return ''
  if (etat.cause === 'limite' && (etat.fin ?? 0) * 1000 < Date.now()) return ''
  return MISE_DE_COTE[etat.cause] ?? ''
}

interface StatutCleMoteur {
  enregistree?: boolean
  indice?: string
  erreur?: string
}

function MoteursRecherche({ parametres, surParametre }: {
  parametres: Parametres
  surParametre: (cle: string, valeur: unknown) => void
}) {
  const moteurs = parametres.moteurs ?? []
  const noms = moteurs.map((m) => m.nom).join(',')
  const [cles, setCles] = useState<Record<string, StatutCleMoteur>>({})
  const [etats, setEtats] = useState<Record<string, { cause?: string; fin?: number }>>({})
  const [tests, setTests] = useState<Record<string, { statut: string; message: string }>>({})
  const [saisies, setSaisies] = useState<Record<string, string>>({})
  const [messages, setMessages] = useState<Record<string, string>>({})
  const majEtats = () =>
    void app.MoteursStatut()
      .then((r) => setEtats(r.etat ?? {}))
      .catch(() => undefined)
  useEffect(() => {
    void Promise.all(
      noms.split(',').filter(Boolean).map((nom) =>
        app.MoteurStatut(nom)
          .then((st) => setCles((p) => ({ ...p, [nom]: st })))
          .catch(() => undefined)),
    )
    majEtats()
  }, [noms])

  const majCle = (nom: string) => {
    void app.MoteurStatut(nom)
      .then((st) => setCles((p) => ({ ...p, [nom]: st })))
      .catch(() => undefined)
    majEtats() // clé changée = fin de la mise de côté
  }
  const changerMoteurs = (maj: (liste: typeof moteurs) => typeof moteurs) =>
    surParametre('moteurs', maj(moteurs))
  const bouger = (index: number, delta: number) => {
    const cible = index + delta
    if (cible < 0 || cible >= moteurs.length) return
    changerMoteurs((liste) => {
      const suite = [...liste]
      const [deplace] = suite.splice(index, 1)
      if (deplace) suite.splice(cible, 0, deplace)
      return suite
    })
  }
  const configurable = (m: { nom: string; url?: string }) =>
    m.nom === 'searxng'
      ? Boolean((m.url ?? '').trim())
      : Boolean(cles[m.nom]?.enregistree)

  return (
    <>
      <h4>Moteurs de recherche</h4>
      <Note>
        SAM essaie les moteurs actifs de haut en bas et s'arrête au premier
        qui trouve. Un moteur sans clé ne peut pas être activé.
      </Note>
      {moteurs.map((m, i) => {
        const nom = MOTEURS_NOMS[m.nom] ?? m.nom
        const deCote = miseDeCote(etats[m.nom])
        const test = tests[m.nom]
        const statutCle = cles[m.nom]
        const messageCarte = messages[m.nom]
        return (
          <div key={m.nom} className="parametres-champ moteur-carte" data-moteur={m.nom}>
            <div className="moteur-tete">
              <span className="parametres-label">{nom}</span>
              <span className="moteur-actions">
                <button
                  type="button"
                  aria-label={`Monter ${nom}`}
                  disabled={i === 0}
                  onClick={() => bouger(i, -1)}
                >
                  ↑
                </button>
                <button
                  type="button"
                  aria-label={`Descendre ${nom}`}
                  disabled={i === moteurs.length - 1}
                  onClick={() => bouger(i, 1)}
                >
                  ↓
                </button>
                <button
                  type="button"
                  className="parametres-bascule"
                  aria-pressed={m.actif}
                  aria-label={`Activer ${nom}`}
                  disabled={!m.actif && !configurable(m)}
                  onClick={() =>
                    changerMoteurs((liste) =>
                      liste.map((x) => (x.nom === m.nom ? { ...x, actif: !m.actif } : x)))}
                >
                  {m.actif ? 'Actif' : 'Inactif'}
                </button>
              </span>
            </div>
            {(m.nom === 'nws' || m.nom === 'searxng') && (
              <div className="parametres-champ">
                <label className="parametres-label" htmlFor={`moteur-url-${m.nom}`}>
                  {m.nom === 'searxng' ? "URL de l'instance (obligatoire)" : 'URL de base'}
                </label>
                <input
                  id={`moteur-url-${m.nom}`}
                  value={m.url ?? ''}
                  placeholder={m.nom === 'searxng' ? 'http://127.0.0.1:8080' : 'https://nws.neva-ci.pro'}
                  onChange={(e) =>
                    changerMoteurs((liste) =>
                      liste.map((x) => (x.nom === m.nom ? { ...x, url: e.target.value } : x)))}
                />
              </div>
            )}
            <div className="parametres-champ">
              <label className="parametres-label" htmlFor={`moteur-cle-${m.nom}`}>
                {statutCle?.enregistree
                  ? `Clé enregistrée ${statutCle.indice ?? ''}`
                  : m.nom === 'searxng'
                    ? 'Clé API (facultative)'
                    : 'Clé API'}
              </label>
              <input
                id={`moteur-cle-${m.nom}`}
                type="password"
                value={saisies[m.nom] ?? ''}
                onChange={(e) => setSaisies((p) => ({ ...p, [m.nom]: e.target.value }))}
              />
              <button
                type="button"
                onClick={() => {
                  const cle = (saisies[m.nom] ?? '').trim()
                  if (!cle) {
                    setMessages((p) => ({ ...p, [m.nom]: 'Colle une clé d’abord' }))
                    return
                  }
                  void app.MoteurEnregistrer(m.nom, cle).then((r) => {
                    if (r.erreur) setMessages((p) => ({ ...p, [m.nom]: r.erreur ?? 'Erreur' }))
                    else {
                      setSaisies((p) => ({ ...p, [m.nom]: '' }))
                      setMessages((p) => ({ ...p, [m.nom]: 'Clé enregistrée' }))
                      majCle(m.nom)
                    }
                  })
                }}
              >
                Enregistrer
              </button>
              {cles[m.nom]?.enregistree && (
                <button
                  type="button"
                  onClick={() =>
                    void app.MoteurSupprimer(m.nom).then(() => {
                      setMessages((p) => ({ ...p, [m.nom]: 'Clé supprimée' }))
                      majCle(m.nom)
                    })}
                >
                  Supprimer
                </button>
              )}
            </div>
            <div className="parametres-champ moteur-test">
              <button
                type="button"
                onClick={() => {
                  setMessages((p) => ({ ...p, [m.nom]: 'Test en cours…' }))
                  void app.MoteurTester(m.nom).then((r) => {
                    setTests((p) => ({
                      ...p,
                      [m.nom]: { statut: String(r.statut), message: String(r.message) },
                    }))
                    setMessages((p) => ({ ...p, [m.nom]: '' }))
                  })
                }}
              >
                Tester
              </button>
              <Note>Utilise 1 recherche de ton crédit.</Note>
              {deCote ? <span className="moteur-statut" data-statut="mise-de-cote">{deCote}</span> : null}
              {test ? (
                <span className="moteur-statut" data-statut={test.statut}>
                  {STATUT_MOTEUR[test.statut] ?? test.statut}
                  {test.message ? ` — ${test.message}` : ''}
                </span>
              ) : null}
              {messageCarte ? <Note>{messageCarte}</Note> : null}
            </div>
          </div>
        )
      })}
    </>
  )
}

function RaccourciParler() {
  const [valeur, setValeur] = useState('')
  const [saisie, setSaisie] = useState<string | null>(null)
  const [erreur, setErreur] = useState('')
  useEffect(() => {
    let vivant = true
    app.RaccourciParler().then((r) => {
      if (!vivant) return
      setValeur(r.valeur ?? '')
      setErreur(r.erreur ?? '')
    }).catch(() => undefined)
    return () => { vivant = false }
  }, [])
  const appliquer = (texte: string) => {
    app.DefinirRaccourciParler(texte).then((r) => {
      setValeur(r.valeur ?? '')
      setErreur(r.erreur ?? '')
      setSaisie(null)
    }).catch((e: unknown) => setErreur(e instanceof Error ? e.message : 'raccourci impossible'))
  }
  return (
    <div className="parametres-champ">
      <label className="parametres-label" htmlFor="raccourci-parler">
        Raccourci « Parler à SAM »
      </label>
      <div>
        <input id="raccourci-parler" value={saisie ?? valeur}
          onChange={(e) => setSaisie(e.target.value)} />
        <button type="button" onClick={() => appliquer(saisie ?? valeur)}>Appliquer</button>
        <button type="button" disabled={!valeur} onClick={() => appliquer('')}>Désactiver</button>
      </div>
      <Note>{valeur ? `Actif : ${valeur}` : 'Raccourci désactivé.'}</Note>
      {erreur && <p className="parametres-note" role="status">{erreur}</p>}
    </div>
  )
}
