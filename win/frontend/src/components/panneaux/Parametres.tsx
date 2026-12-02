// Panneau Paramètres — navigation par sections (lot 1 : Apparence + Agent
// réellement branchés ; les autres sections annoncent leur lot). Présentationnel :
// la lecture/écriture des réglages et leur application passent par Chat.tsx et
// le pont (settings_get / settings_set).
import { useState } from 'react'
import type { Parametres } from '../../parametres'
import { PALETTES, PERMISSIONS } from '../../parametres'
import './parametres.css'

interface ParametresProps {
  parametres: Parametres | null
  surParametre: (cle: string, valeur: unknown) => void
}

type SectionId =
  | 'apparence'
  | 'agent'
  | 'api'
  | 'competences'
  | 'credit'
  | 'coffre'
  | 'faq'
  | 'connecteurs'
  | 'remote'

const SECTIONS: Array<{ id: SectionId; nom: string }> = [
  { id: 'apparence', nom: 'Apparence' },
  { id: 'agent', nom: 'Agent' },
  { id: 'api', nom: 'API et Modèles' },
  { id: 'competences', nom: 'Compétences' },
  { id: 'credit', nom: 'Crédit API' },
  { id: 'coffre', nom: 'Coffre' },
  { id: 'faq', nom: 'FAQ' },
  { id: 'connecteurs', nom: 'Connecteurs' },
  { id: 'remote', nom: 'Remote' },
]

function Note({ children }: { children: string }) {
  return <p className="parametres-note">{children}</p>
}

function AVenir({ children }: { children: string }) {
  return (
    <div className="parametres-a-venir">
      <span className="badge-a-venir">À venir</span>
      <p>{children}</p>
    </div>
  )
}

export default function Parametres({ parametres, surParametre }: ParametresProps) {
  const [section, setSection] = useState<SectionId>('apparence')

  if (!parametres) {
    return (
      <div className="contenu-panneau">
        <p className="panneau-vide">Chargement des paramètres…</p>
      </div>
    )
  }

  return (
    <div className="parametres-corps">
      <nav className="parametres-nav" aria-label="Sections des paramètres">
        {SECTIONS.map((s) => (
          <button
            key={s.id}
            type="button"
            className={`parametres-nav-item${section === s.id ? ' actif' : ''}`}
            aria-current={section === s.id ? 'page' : undefined}
            onClick={() => setSection(s.id)}
          >
            {s.nom}
          </button>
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
          </section>
        )}

        {section === 'agent' && (
          <section>
            <h3>Agent</h3>
            <Note>
              Ces réglages préparent la consigne de tour (lot 2). Tant que ce lot n’est pas
              livré, ils n’agissent pas encore sur l’exécution de SAM. La protection restera
              une consigne stricte, pas une sandbox système.
            </Note>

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
            </div>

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
          </section>
        )}

        {section === 'api' && (
          <section>
            <h3>API et Modèles</h3>
            <AVenir>
              Statut des clés du coffre (jamais leur valeur), fournisseurs et modèle prioritaire —
              branché au lot 2.
            </AVenir>
          </section>
        )}

        {section === 'competences' && (
          <section>
            <h3>Compétences</h3>
            <AVenir>
              Liste réelle des skills de .agent/skills et activation par session — branchée au lot 2.
            </AVenir>
          </section>
        )}

        {section === 'credit' && (
          <section>
            <h3>Crédit API</h3>
            <AVenir>
              Suivi local des coûts cumulés par le pont. Le solde des fournisseurs n’est pas
              consultable ici — lot 3.
            </AVenir>
          </section>
        )}

        {section === 'coffre' && (
          <section>
            <h3>Coffre</h3>
            <AVenir>
              Statut du coffre chiffré et rappel de configuration, sans jamais afficher les clés — lot 3.
            </AVenir>
          </section>
        )}

        {section === 'faq' && (
          <section>
            <h3>FAQ</h3>
            <AVenir>Aide sur les mots de passe, sessions, erreurs courantes et permissions — lot 3.</AVenir>
          </section>
        )}

        {section === 'connecteurs' && (
          <section>
            <h3>Connecteurs</h3>
            <AVenir>Browse et MCP arrivent en phase 2 — aucune connexion n’est active aujourd’hui.</AVenir>
          </section>
        )}

        {section === 'remote' && (
          <section>
            <h3>Remote</h3>
            <AVenir>Accès distant (OpenTunnel) prévu en phase 2.</AVenir>
          </section>
        )}
      </div>
    </div>
  )
}
