// Lot 19-37 : l'Accueil, page vitrine. Seulement de vraies données (agenda,
// résumé, actualités, classeur, PC, documents) ; un bloc sans rien à dire
// n'apparaît pas. La discussion en cours reste ouverte derrière.
import { useEffect, useState } from 'react'
import type { MutableRefObject, ReactNode } from 'react'
import { app, type SessionInfo } from '../wails'
import { MOIS_FR, type ElementAgenda } from '../agenda'
import { normaliserEtatClasseur, type ResumeFicheClasseur } from '../classeur'
import { formaterDateDocument } from './panneaux/Documents'
import type { HumeurRobot } from '../etat-robot'
import { dateResumeSession, JOURS_SEMAINE } from '../resumes'
import { salutation } from './Accueil'
import Robot from './Robot'
import { Fond, Rond } from './panneaux/monpc-dessins'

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

function Savoir({ icone, titre, detail, niveau, surClic }: {
  icone: string; titre: string; detail?: string; niveau?: string; surClic: () => void
}) {
  return (
    <li>
      <button type="button" onClick={surClic}>
        <Rond nom={icone} niveau={niveau} />
        <span className="vitrine-texte">{titre}{detail && <small>{detail}</small>}</span>
      </button>
    </li>
  )
}

export default function PageAccueil({
  humeur, prenom, reprise, agenda, documents, resume, nouveautes, etatPC, version, memoire, children,
  surDemander, surReprendre, surResumes, surAgenda, surActualites, surFiche, surMonPC, surCreer, surDocument,
}: {
  humeur: HumeurRobot
  prenom: string
  reprise: DiscussionAReprendre | null
  agenda: boolean // module allumé
  documents: boolean // module allumé
  resume?: SessionInfo
  nouveautes: number
  etatPC: { niveau: string; phrase: string } | null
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
  const aSavoir = Boolean(resumeDuJour) || nouveautes > 0 || fiche !== null || etatPC !== null
  return (
    <>
    <Fond />
    <div className="vitrine-defile">
    <div className="vitrine">
      <header className="vitrine-bloc">
        <div className="vitrine-robot"><Robot humeur={humeur} /></div>
        <div className="vitrine-bonjour">
          <h1>{salutation(maintenant.getHours(), prenom)}</h1>
          <p>{dateLongue(maintenant)}</p>
        </div>
        <button type="button" className="vitrine-demander" onClick={surDemander}>Demander à SAM</button>
      </header>
      {children}
      {reprise && (
        <section className="vitrine-reprise" aria-label="Dernière discussion">
          <Rond nom="sam" />
          <div>
            <strong>{reprise.titre}</strong>
            <span role="status">{reprise.etat}</span>
          </div>
          <button type="button" onClick={surReprendre}>Reprendre</button>
        </section>
      )}
      {(agenda || aSavoir) && (
        <div className="vitrine-colonnes">
          {agenda && (
            <section className="vitrine-bloc" aria-label="Ta journée">
              <h2>Ta journée</h2>
              {elements.length === 0 ? (
                <button type="button" className="journee-vide" onClick={surAgenda}>
                  Rien de prévu aujourd'hui. Ajouter un rendez-vous
                </button>
              ) : (
                <ul>
                  {elements.slice(0, LIGNES_MAX).map((e) => (
                    <li key={`${e.id}-${e.occurrence}`}>
                      <button type="button" onClick={surAgenda}>
                        <span className={`journee-heure${e.en_retard ? ' retard' : ''}`}>{quand(e)}</span>
                        <span className="vitrine-texte">{e.titre}{e.client ? `, ${e.client}` : ''}</span>
                      </button>
                    </li>
                  ))}
                  {elements.length > LIGNES_MAX && (
                    <li>
                      <button type="button" onClick={surAgenda}>
                        Voir les {elements.length - LIGNES_MAX} autres
                      </button>
                    </li>
                  )}
                </ul>
              )}
            </section>
          )}
          {aSavoir && (
            <section className="vitrine-bloc" aria-label="À savoir">
              <h2>À savoir</h2>
              <ul>
                {etatPC && (
                  <Savoir icone="tout" niveau={etatPC.niveau} titre="Ton PC" detail={etatPC.phrase} surClic={surMonPC} />
                )}
                {resumeDuJour && (
                  <Savoir icone="idee" titre="Ton résumé du matin est prêt" surClic={surResumes} />
                )}
                {nouveautes > 0 && (
                  <Savoir icone="monde" surClic={surActualites}
                    titre={`${nouveautes} ${nouveautes > 1 ? 'nouveaux articles' : 'nouvel article'}`}
                    detail="Dans Actualités" />
                )}
                {fiche && (
                  <Savoir icone="notes" titre={`Dans ton classeur : ${fiche.titre}`} detail={fiche.apercu}
                    surClic={() => surFiche(fiche.cle)} />
                )}
              </ul>
            </section>
          )}
        </div>
      )}
      {documents && (
        <section aria-label="Créer">
          <h2>Créer</h2>
          <div className="vitrine-creer">
            {CREER.map(([type, nom, icone]) => (
              <button key={type} type="button" onClick={() => surCreer(type)}>
                <Rond nom={icone} />{nom}
              </button>
            ))}
          </div>
        </section>
      )}
      {documents && donnees.documents.length > 0 && (
        <section className="vitrine-bloc" aria-label="Derniers documents">
          <h2>Derniers documents</h2>
          <ul>
            {donnees.documents.map((d) => (
              <li key={String(d.chemin_json)}>
                <button type="button" onClick={() => surDocument(d)}>
                  <Rond nom="documents" />
                  <span className="vitrine-texte">{d.titre}</span>
                  <span className="vitrine-date">{formaterDateDocument(d.date)}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
    </div>
    </>
  )
}
