// Lot 19-37, refait au 19-40 : l'Accueil, page vitrine. En haut, une grande
// forme dit l'état du PC ; puis quatre tuiles et de larges cartes. Seulement de vraies données (agenda,
// résumé, actualités, classeur, PC, documents) ; un bloc sans rien à dire
// n'apparaît pas. La discussion en cours reste ouverte derrière.
import { useEffect, useState } from 'react'
import type { MutableRefObject, ReactNode } from 'react'
import { app, type SessionInfo } from '../wails'
import { MOIS_FR, type ElementAgenda } from '../agenda'
import { normaliserEtatClasseur, type ResumeFicheClasseur } from '../classeur'
import { formaterDateDocument } from './panneaux/Documents'
import type { EtatSante } from '../monpc'
import { dateResumeSession, JOURS_SEMAINE } from '../resumes'
import { salutation } from './Accueil'
import { Icone } from './panneaux/monpc-dessins'

const LIGNES_MAX = 5
const DOCUMENTS_MAX = 4
const CREER = [
  ['devis', 'Devis', 'prix'],
  ['intervention', "Fiche d'intervention", 'outil'],
  ['rapport', 'Rapport', 'documents'],
  ['tableur', 'Tableur', 'tableur'],
] as const

export interface DonneesAccueil {
  elements: ElementAgenda[]
  fiche: ResumeFicheClasseur | null
  documents: Record<string, any>[]
}
export const ACCUEIL_VIDE: DonneesAccueil = { elements: [], fiche: null, documents: [] }

export interface DiscussionAReprendre {
  titre: string
  etat: string
}

function jourLocal(date: Date): string {
  const deux = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${deux(date.getMonth() + 1)}-${deux(date.getDate())}`
}

function dateLongue(date: Date): string {
  const jour = JOURS_SEMAINE[date.getDay()] ?? ''
  const numero = date.getDate() === 1 ? '1er' : date.getDate()
  return `${jour.charAt(0).toUpperCase()}${jour.slice(1)} ${numero} ${(MOIS_FR[date.getMonth()] ?? '').toLowerCase()} ${date.getFullYear()}`
}

// Ce qui reste à faire aujourd'hui, les retards d'abord.
export function journee(occurrences: ElementAgenda[], jour: string): ElementAgenda[] {
  return occurrences
    .filter((o) => o.titre && !/^(fait|annul)/i.test(o.statut || '')
      && (o.en_retard || o.debut.slice(0, 10) === jour))
    .sort((a, b) => Number(b.en_retard) - Number(a.en_retard) || a.debut.localeCompare(b.debut))
}

function quand(e: ElementAgenda): string {
  if (e.en_retard) return 'En retard'
  return e.journee_entiere ? 'Aujourd’hui' : e.debut.slice(11, 16) || 'Aujourd’hui'
}

type Niveau = 'vert' | 'orange' | 'rouge' | 'inconnu'
const TITRES_PC: Record<Niveau, string> = {
  vert: 'Ton PC va bien',
  orange: 'Ton PC est à surveiller',
  rouge: 'Ton PC a besoin de toi',
  inconnu: 'Ton PC n’est pas encore vérifié',
}
const SIGNES_PC: Record<Niveau, string> = {
  vert: 'M5 12.5l4.5 4.5L19 7.5', orange: 'M12 6v7.5M12 17.5v.1', rouge: 'M12 6v7.5M12 17.5v.1',
  inconnu: 'M7 12h.1M12 12h.1M17 12h.1',
}
const POINTS_PC = 3

// Ce qui ne va pas d'abord, puis ce qui va bien.
export function pointsPC(etat: EtatSante): Array<{ cle: string; nom: string; phrase: string; niveau: string }> {
  const sections = etat.sections ?? []
  return ['rouge', 'orange', 'vert']
    .flatMap((niveau) => sections.filter((x) => x.niveau === niveau))
    .slice(0, POINTS_PC)
}

function BulleEtat({ niveau }: { niveau: Niveau }) {
  return (
    <svg className={`bulle-etat ${niveau}`} viewBox="0 0 215 200" aria-hidden="true">
      <path className="bulle-halo" d="M60 10Q100-8 140 12L188 44Q216 66 207 106L190 156Q176 190 138 192L72 196Q34 194 18 160L4 96Q0 54 30 32Z" />
      <path className="bulle-forme" d="M74 24Q106 10 136 26L176 54Q196 72 190 104L176 148Q164 174 134 176L80 178Q48 176 36 150L22 98Q18 62 44 44Z" />
      <path className="bulle-ecran" d="M66 60h84a9 9 0 0 1 9 9v50a9 9 0 0 1-9 9H66a9 9 0 0 1-9-9V69a9 9 0 0 1 9-9ZM96 128h24v11H96ZM82 139h52a3 3 0 0 1 0 6H82a3 3 0 0 1 0-6Z" />
      <g transform="translate(84 70)">
        <path className="bulle-signe" transform="scale(2)" d={SIGNES_PC[niveau]} />
      </g>
    </svg>
  )
}

function Carte({ titre, children, action, surClic }: {
  titre: string; children: ReactNode; action?: string; surClic?: () => void
}) {
  return (
    <section className="vitrine-carte" aria-label={titre}>
      <div>
        <h2>{titre}</h2>
        {children}
      </div>
      {action && <button type="button" className="vitrine-bouton" onClick={surClic}>{action}</button>}
    </section>
  )
}

export default function PageAccueil({
  prenom, reprise, agenda, documents, resume, nouveautes, etatPC, version, memoire, children,
  surDemander, surReprendre, surResumes, surAgenda, surActualites, surFiche, surMonPC, surCreer, surDocument,
}: {
  prenom: string
  reprise: DiscussionAReprendre | null
  agenda: boolean // module allumé
  documents: boolean // module allumé
  resume?: SessionInfo
  nouveautes: number
  etatPC: EtatSante | null // null = module Mon PC éteint
  version: string // change quand une tâche, un rappel ou une fiche change
  memoire: MutableRefObject<DonneesAccueil> // dernier affichage : pas de page vide au retour
  children?: ReactNode // avis de l'appli (mise à jour, rappels dus…)
  surDemander: () => void
  surReprendre: () => void
  surResumes: () => void
  surAgenda: () => void
  surActualites: () => void
  surFiche: (cle: string) => void
  surMonPC: () => void
  surCreer: (type: string) => void
  surDocument: (document: Record<string, any>) => void
}) {
  const [donnees, setDonnees] = useState(memoire.current)
  const maintenant = new Date()
  const jour = jourLocal(maintenant)

  useEffect(() => {
    let vivant = true
    const garder = (partie: Partial<DonneesAccueil>) => {
      if (!vivant) return
      memoire.current = { ...memoire.current, ...partie }
      setDonnees(memoire.current)
    }
    // Chaque bloc se charge seul : une panne de l'un ne cache pas les autres.
    const charger = [
      async () => {
        if (!agenda) return garder({ elements: [] })
        const rep = await app.AgendaOutil('lister', { debut: jour, fin: jour })
        if (!rep?.erreur) garder({ elements: journee((rep?.occurrences as ElementAgenda[]) ?? [], jour) })
      },
      async () => {
        const classeur = normaliserEtatClasseur(await app.ClasseurLister('', ''))
        garder({ fiche: classeur.fiches.find((f) => !f.privee) ?? null })
      },
      async () => {
        if (!documents) return garder({ documents: [] })
        const rep = await app.DocumentsOutil('liste', {})
        if (rep?.erreur) return
        garder({
          documents: [...((rep?.documents as Record<string, any>[]) ?? [])]
            .sort((a, b) => String(b.date ?? '').localeCompare(String(a.date ?? '')))
            .slice(0, DOCUMENTS_MAX),
        })
      },
    ]
    for (const bloc of charger) void bloc().catch(() => undefined)
    return () => {
      vivant = false
    }
  }, [agenda, documents, jour, version, memoire])

  const { elements, fiche } = donnees
  const resumeDuJour = agenda && resume && dateResumeSession(resume) === jour
  const niveau: Niveau = etatPC && etatPC.niveau in TITRES_PC ? etatPC.niveau : 'inconnu'
  const salut = salutation(maintenant.getHours(), prenom)
  const reste = elements.length - LIGNES_MAX
  return (
    <div className="vitrine">
      <header className="vitrine-tete">
        {etatPC && <BulleEtat niveau={niveau} />}
        <div className="vitrine-etat">
          {etatPC ? (
            <>
              <p className="vitrine-salut">{salut}, {dateLongue(maintenant).toLowerCase()}</p>
              <h1>{niveau === 'inconnu' && etatPC.enCours ? 'Vérification de ton PC…' : TITRES_PC[niveau]}</h1>
              <ul>
                {pointsPC(etatPC).map((x) => (
                  <li key={x.cle} className={`point ${x.niveau}`}>
                    <span><strong>{x.nom}</strong> : {x.phrase}</span>
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <>
              <h1>{salut}</h1>
              <p className="vitrine-salut">{dateLongue(maintenant)}</p>
            </>
          )}
          <div className="vitrine-actions">
            <button type="button" className="vitrine-demander" onClick={surDemander}>Demander à SAM</button>
            {etatPC && <button type="button" className="vitrine-bouton" onClick={surMonPC}>Voir mon PC</button>}
          </div>
        </div>
      </header>
      {children}
      {documents && (
        <section className="vitrine-tuiles" aria-label="Créer">
          {CREER.map(([type, nom, icone]) => (
            <button key={type} type="button" onClick={() => surCreer(type)}>
              <Icone nom={icone} taille={28} />{nom}
            </button>
          ))}
        </section>
      )}
      {reprise && (
        <Carte titre="Dernière discussion" action="Reprendre" surClic={surReprendre}>
          <p className="vitrine-fort">{reprise.titre}</p>
          <p className="point" role="status">{reprise.etat}</p>
        </Carte>
      )}
      {agenda && (
        <Carte titre="Ta journée" action={elements.length === 0 ? 'Ajouter un rendez-vous' : 'Ouvrir l’agenda'} surClic={surAgenda}>
          {elements.length === 0 ? <p className="point inconnu">Rien de prévu aujourd’hui</p> : (
            <ul>
              {elements.slice(0, LIGNES_MAX).map((e) => (
                <li key={`${e.id}-${e.occurrence}`} className={`point${e.en_retard ? ' rouge' : ''}`}>
                  <span><strong>{quand(e)}</strong> {e.titre}{e.client ? `, ${e.client}` : ''}</span>
                </li>
              ))}
              {reste > 0 && <li className="point inconnu">et {reste} de plus</li>}
            </ul>
          )}
        </Carte>
      )}
      {resumeDuJour && (
        <Carte titre="Résumé du matin" action="Lire le résumé" surClic={surResumes}>
          <p className="point">Il est prêt</p>
        </Carte>
      )}
      {nouveautes > 0 && (
        <Carte titre="Actualités" action="Lire les actualités" surClic={surActualites}>
          <p className="point">{nouveautes} {nouveautes > 1 ? 'nouveaux articles' : 'nouvel article'}</p>
        </Carte>
      )}
      {fiche && (
        <Carte titre="Dans ton classeur" action="Ouvrir la fiche" surClic={() => surFiche(fiche.cle)}>
          <p className="vitrine-fort">{fiche.titre}</p>
          {fiche.apercu && <p className="vitrine-apercu">{fiche.apercu}</p>}
        </Carte>
      )}
      {documents && donnees.documents.length > 0 && (
        <Carte titre="Derniers documents">
          <ul className="vitrine-documents">
            {donnees.documents.map((d) => (
              <li key={String(d.chemin_json)}>
                <button type="button" onClick={() => surDocument(d)}>
                  <Icone nom="documents" />
                  <span>{d.titre}</span>
                  <small>{formaterDateDocument(d.date)}</small>
                </button>
              </li>
            ))}
          </ul>
        </Carte>
      )}
    </div>
  )
}
