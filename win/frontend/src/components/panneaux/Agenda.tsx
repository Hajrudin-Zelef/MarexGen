// Lot 18-4 A : onglet Agenda — vues Mois / Semaine / Jour / Année / Liste
// (lundi–dimanche, français, choix gardé ; petite fenêtre : Liste d'abord).
// Le jour choisi (ancre) a son programme détaillé à côté du calendrier.
// Ajouter par bouton ou clic sur une case, glisser pour déplacer avec
// Annuler, répétition Celui-ci / suivants / Tous, conflit signalé
// jamais bloqué, suppression Oui/Non (« Non » par défaut).
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { app } from '../../wails'
import {
  ajouterJours, dateFr, ecouterAgenda, estAutomatique, fenetreVue, heureFr,
  jourISO, titrePeriode, type ElementAgenda, type RappelSpec,
  type VueAgenda,
} from '../../agenda'
import { BarrePages, MenuAfficher, useListe } from '../Listes'
import { Question } from './TableurPanneaux'
import {
  categorieDe, CATEGORIES, GrilleHeures, MiniMois, numeroSemaine, VueAnnee, VueMois,
  type Categorie,
} from './AgendaCalendrier'
import { useEntree } from './monpc-effets'
import { feriesDu, prochainsFeries } from '../../jours-feries'
import './agenda.css'

const VUES: Array<[VueAgenda, string]> = [
  ['mois', 'Mois'], ['semaine', 'Semaine'], ['jour', 'Jour'], ['annee', 'Année'], ['liste', 'Liste'],
]

interface Brouillon {
  id?: string
  occurrence?: string
  repete?: boolean
  genre: string
  titre: string
  date: string
  heure: string
  journee_entiere: boolean
  duree_minutes: number
  lieu: string
  client: string
  priorite: string
  important: boolean
  note: string
  document: string
  veille: boolean
  veille_heure: string
  minutes_avant: string
  repetition: string
  repetition_fin: string
  intervalle: number
  type_rdv: string
  rapport_demande: boolean
  statut: string
  contrat_id?: string
  visite_id?: string
}

function rappelsBrouillon(rappels: RappelSpec[]) {
  const veille = rappels.find((r) => r.genre === 'veille')
  const minutes = rappels.find((r) => r.minutes !== undefined)
  return {
    veille: Boolean(veille), veille_heure: veille?.heure ?? '18:00',
    minutes_avant: minutes ? String(minutes.minutes) : '',
  }
}

function brouillonVide(date: string, rappels: RappelSpec[]): Brouillon {
  return {
    genre: 'rendez-vous', titre: '', date, heure: '10:00',
    journee_entiere: false, duree_minutes: 60, lieu: '', client: '',
    priorite: 'normale', important: false, note: '', document: '',
    ...rappelsBrouillon(rappels),
    repetition: '', repetition_fin: '', intervalle: 1,
    type_rdv: 'autre', rapport_demande: false, statut: 'a_faire',
  }
}

function brouillonDe(e: ElementAgenda): Brouillon {
  return {
    id: e.id, occurrence: e.occurrence, repete: e.repete,
    genre: e.genre, titre: e.titre, date: e.debut.slice(0, 10),
    heure: e.journee_entiere ? '10:00' : e.debut.slice(11, 16),
    journee_entiere: e.journee_entiere, duree_minutes: e.duree_minutes,
    lieu: e.lieu, client: e.client, priorite: e.priorite,
    important: e.important, note: e.note, document: e.document,
    ...rappelsBrouillon(e.rappels),
    repetition: e.repetition?.frequence ?? '',
    repetition_fin: e.repetition?.fin ?? '',
    intervalle: e.repetition?.intervalle ?? 1,
    type_rdv: e.type_rdv ?? 'autre',
    rapport_demande: Boolean(e.rapport_demande), statut: e.statut,
    contrat_id: e.contrat_id, visite_id: e.visite_id,
  }
}

function elementDe(b: Brouillon): Record<string, unknown> {
  const rappels: Array<Record<string, unknown>> = []
  if (b.veille) rappels.push({ genre: 'veille', heure: b.veille_heure })
  if (b.minutes_avant !== '') {
    rappels.push({ minutes: Number(b.minutes_avant) })
  }
  return {
    id: b.id, genre: b.genre, titre: b.titre.trim(),
    debut: b.journee_entiere ? b.date : `${b.date}T${b.heure}:00`,
    journee_entiere: b.journee_entiere, duree_minutes: b.duree_minutes,
    lieu: b.lieu, client: b.client, priorite: b.priorite,
    important: b.important, note: b.note, document: b.document,
    type_rdv: b.genre === 'rendez-vous' ? b.type_rdv : 'autre',
    rapport_demande: b.genre === 'rendez-vous' && b.rapport_demande,
    rappels, statut: b.statut,
    contrat_id: b.contrat_id, visite_id: b.visite_id,
    repetition: b.repetition
      ? { frequence: b.repetition, fin: b.repetition_fin,
          intervalle: b.repetition === 'semaine' ? b.intervalle : 1 }
      : null,
  }
}

// Hors du composant : une page remontée ne rouvre pas l'ancienne demande.
let demandeTraitee = 0

export default function Agenda({
  surOuvrirDocument,
  surOuvrirBrouillon,
  demandeExterne,
}: {
  surOuvrirDocument?: (type: string, donnees: Record<string, unknown>) => void
  surOuvrirBrouillon?: (brouillonId: string) => void
  // Lot 18-5 B : visite de contrat à mettre dans l'agenda.
  demandeExterne?: {
    cle: number; visite: Record<string, unknown>
  } | null
} = {}) {
  const [vue, setVue] = useState<VueAgenda>(() => {
    try {
      const gardee = localStorage.getItem('marexgen:vue-agenda')
      const connue = VUES.find(([cle]) => cle === gardee)
      if (connue) return connue[0]
    } catch { /* stockage indisponible */ }
    return 'mois'
  })
  const [petite, setPetite] = useState(
    () => typeof window !== 'undefined' && window.innerWidth < 760)
  // Petite fenêtre : Liste au départ, mais les autres vues restent possibles.
  const [vuePetite, setVuePetite] = useState<VueAgenda>('liste')
  const [caches, setCaches] = useState<Categorie[]>([])
  const [ancre, setAncre] = useState(() => new Date())
  const [occurrences, setOccurrences] = useState<ElementAgenda[]>([])
  const [clients, setClients] = useState<string[]>([])
  const [documents, setDocuments] = useState<string[]>([])
  const [erreur, setErreur] = useState('')
  const [info, setInfo] = useState('')
  const [propositionRythme, setPropositionRythme] = useState<any>(null)
  const [brouillon, setBrouillon] = useState<Brouillon | null>(null)
  const [portee, setPortee] = useState<string | null>(null)
  const [aSupprimer, setASupprimer] = useState<ElementAgenda | null>(null)
  const [porteeSuppression, setPorteeSuppression] = useState<string | null>(null)
  const [deplace, setDeplace] = useState<{
    element: ElementAgenda; retour: unknown
  } | null>(null)
  const [rappelsDefaut, setRappelsDefaut] = useState<RappelSpec[]>(
    [{ genre: 'veille', heure: '18:00' }, { minutes: 60 }])
  const demande = useRef(0)
  const glisse = useRef<ElementAgenda | null>(null)
  const [deplacementAttente, setDeplacementAttente] = useState<{
    element: ElementAgenda; jour: Date; heure?: string
  } | null>(null)
  const vueEffective: VueAgenda = petite ? vuePetite : vue

  // Choisir un jour ne rejoue rien ; changer de vue ou de période, si.
  const page = useRef<HTMLDivElement | null>(null)
  useEntree(page, `${vueEffective}|${vueEffective === 'liste' ? '' : fenetreVue(vueEffective, ancre).debut}`)

  useEffect(() => {
    const surTaille = () => setPetite(window.innerWidth < 760)
    window.addEventListener('resize', surTaille)
    return () => window.removeEventListener('resize', surTaille)
  }, [])

  // Choisir un jour dans le mois déjà montré ne relit rien.
  const fenetre = fenetreVue(vueEffective, ancre)
  const { debut: debutFenetre, fin: finFenetre } = fenetre
  const charger = useCallback(async () => {
    const numero = ++demande.current
    const rep = await app.AgendaOutil('lister', {
      debut: debutFenetre, fin: finFenetre,
    })
    if (numero !== demande.current) return // période déjà changée
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return
    }
    const toutes = (rep.occurrences as ElementAgenda[]) ?? []
    const jour = jourISO(new Date())
    setOccurrences(vueEffective === 'liste'
      ? toutes.filter((o) => o.en_retard || o.debut.slice(0, 10) >= jour)
      : toutes)
    if (Array.isArray(rep.rappels_defaut)) {
      setRappelsDefaut(rep.rappels_defaut as RappelSpec[])
    }
    setClients((rep.clients as string[]) ?? [])
    setDocuments((rep.documents as string[]) ?? [])
  }, [vueEffective, debutFenetre, finFenetre])

  useEffect(() => {
    void charger()
    return ecouterAgenda(() => void charger())
  }, [charger])

  // Lot 18-5 B : formulaire de rendez-vous rempli depuis une visite
  // de contrat (type, client, site, date) ; une fois créé, le
  // rendez-vous seul sonne, la visite automatique disparaît.
  useEffect(() => {
    if (!demandeExterne || demandeExterne.cle === demandeTraitee) return
    demandeTraitee = demandeExterne.cle
    const v = demandeExterne.visite
    const date = String(v.date ?? jourISO(new Date())).slice(0, 10)
    setAncre(new Date(`${date}T12:00:00`))
    setBrouillon({
      ...brouillonVide(date, rappelsDefaut),
      titre: String(v.titre ?? 'Visite de contrat'),
      client: String(v.client ?? ''),
      lieu: String(v.lieu ?? ''),
      type_rdv: String(v.type_rdv ?? 'intervention'),
      contrat_id: String(v.contrat_id ?? ''),
      visite_id: String(v.visite_id ?? ''),
    })
    setPortee(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [demandeExterne])

  function choisirVue(nouvelle: VueAgenda) {
    if (petite) {
      setVuePetite(nouvelle)
      return
    }
    setVue(nouvelle)
    try { localStorage.setItem('marexgen:vue-agenda', nouvelle) } catch { /* */ }
  }

  function naviguer(sens: number) {
    if (vueEffective === 'jour') setAncre(ajouterJours(ancre, sens))
    else if (vueEffective === 'semaine') setAncre(ajouterJours(ancre, 7 * sens))
    else if (vueEffective === 'mois') {
      setAncre(new Date(ancre.getFullYear(), ancre.getMonth() + sens, 1))
    } else if (vueEffective === 'annee') {
      setAncre(new Date(ancre.getFullYear() + sens, 0, 1))
    }
  }

  async function enregistrer(evenement: FormEvent) {
    evenement.preventDefault()
    if (!brouillon || !brouillon.titre.trim()) return
    if (brouillon.id && brouillon.repete && portee === null) {
      setPortee('choisir')
      return
    }
    const rep = await app.AgendaOutil('ecrire', {
      element: elementDe(brouillon),
      occurrence: brouillon.occurrence,
      portee: portee && portee !== 'choisir' ? portee : 'tous',
    })
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return
    }
    setErreur('')
    setBrouillon(null)
    setPortee(null)
    if (rep.retour?.proposition_rythme) {
      setPropositionRythme(rep.retour.proposition_rythme)
    }
    void charger()
  }

  async function supprimer(element: ElementAgenda, porteeSuppr: string) {
    if (element.source === 'tache') {
      app.SupprimerTache(element.id.replace(/^tache-/, ''))
    } else {
      const rep = await app.AgendaOutil('supprimer', {
        id: element.id, occurrence: element.occurrence,
        portee: porteeSuppr,
      })
      if (rep.erreur) setErreur(String(rep.erreur))
    }
    setASupprimer(null)
    void charger()
  }

  async function deposer(jour: Date, heure?: string) {
    const element = glisse.current
    glisse.current = null
    if (!element || estAutomatique(element)) return
    const memeHeure = !heure || element.journee_entiere || element.debut.slice(11, 16) === heure
    if (element.debut.slice(0, 10) === jourISO(jour) && memeHeure) return
    // Répétition déplacée : même question que modifier/supprimer.
    if (element.repete && element.source !== 'tache') {
      setDeplacementAttente({ element, jour, heure })
      return
    }
    await appliquerDeplacement(element, jour, 'tous', heure)
  }

  async function appliquerDeplacement(
    element: ElementAgenda, jour: Date, porteeDepl: string, heure?: string,
  ) {
    const avant = element.debut
    const nouveauJour = jourISO(jour)
    // Même heure et même décalage horaire, sauf heure choisie dans la grille.
    const nouveauDebut = element.journee_entiere ? nouveauJour
      : nouveauJour + (heure ? `T${heure}${avant.slice(16)}` : avant.slice(10))
    if (avant === nouveauDebut) return
    let retour: unknown = null
    if (element.source === 'tache') {
      app.DefinirDateTache(element.id.replace(/^tache-/, ''),
        nouveauDebut)
    } else {
      const rep = await app.AgendaOutil('ecrire', {
        element: {
          ...elementDe(brouillonDe(element)),
          debut: nouveauDebut,
        },
        occurrence: element.occurrence,
        portee: porteeDepl,
      })
      if (rep.erreur) {
        setErreur(String(rep.erreur))
        return
      }
      retour = rep.retour
    }
    setDeplace({ element, retour })
    void charger()
  }

  async function annulerDeplacement() {
    if (!deplace) return
    const { element, retour } = deplace
    if (element.source === 'tache') {
      app.DefinirDateTache(element.id.replace(/^tache-/, ''), element.debut)
    } else {
      const rep = await app.AgendaOutil('restaurer', { retour })
      if (rep.erreur) {
        setErreur(String(rep.erreur))
        return
      }
    }
    setDeplace(null)
    void charger()
  }

  const parJour = useMemo(() => {
    const carte = new Map<string, ElementAgenda[]>()
    for (const o of occurrences) {
      if (caches.includes(categorieDe(o))) continue
      const jour = o.debut.slice(0, 10)
      carte.set(jour, [...(carte.get(jour) ?? []), o])
    }
    for (const liste of carte.values()) {
      liste.sort((a, b) => Number(b.journee_entiere) - Number(a.journee_entiere)
        || a.debut.localeCompare(b.debut))
    }
    return carte
  }, [occurrences, caches])

  const etatListe = useListe('agenda-liste', occurrences, {
    cleFiltre: vueEffective,
  })
  const aujourdhui = jourISO(new Date())

  // Lot 18-4 B : clic sur une échéance document = document prérempli
  // (client, date, lieu du rendez-vous, rien d'inventé).
  function ouvrirDocumentAuto(e: ElementAgenda) {
    // Déjà commencé : le même brouillon, pas un deuxième.
    if (e.brouillon_id && surOuvrirBrouillon) {
      surOuvrirBrouillon(e.brouillon_id)
      return
    }
    if (!surOuvrirDocument || !e.type_document) return
    const lien = {
      _agenda_element_id: e.rdv_id, _agenda_occurrence: e.rdv_occurrence,
    }
    const heureDebut = !e.journee_rdv && e.debut_rdv?.includes('T')
      ? e.debut_rdv.slice(11, 16) : undefined
    surOuvrirDocument(e.type_document, {
      client: e.client ? { nom: e.client } : undefined,
      date: (e.debut_rdv ?? e.debut).slice(0, 10),
      objet: e.titre_rdv ?? '',
      ...(e.type_document === 'intervention'
        ? { site: e.lieu, heure_debut: heureDebut }
        : { lieu: e.lieu,
          ...(e.sorte === 'rapport' ? { nature: 'intervention' } : {}) }),
      ...lien,
    })
  }

  async function preparerFicheContrat(e: ElementAgenda) {
    if (e.brouillon_id && surOuvrirBrouillon) {
      surOuvrirBrouillon(e.brouillon_id)
      return
    }
    const rep = await app.DocumentsOutil('contrats-preparer-fiche', {
      contrat_id: e.contrat_id, visite_id: e.visite_id,
    })
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return
    }
    const id = rep.brouillon_id ?? rep.brouillon?.id
    if (id && surOuvrirBrouillon) surOuvrirBrouillon(String(id))
  }

  function mettreDansAgenda(e: ElementAgenda) {
    setBrouillon({
      ...brouillonVide(e.debut.slice(0, 10), rappelsDefaut),
      titre: e.titre, client: e.client, lieu: e.lieu,
      type_rdv: 'intervention',
      contrat_id: e.contrat_id, visite_id: e.visite_id,
    })
    setPortee(null)
  }

  async function pasBesoin(e: ElementAgenda) {
    const rep = await app.AgendaOutil('pas-besoin', {
      element_id: e.rdv_id, occurrence: e.rdv_occurrence, sorte: e.sorte,
    })
    if (rep.erreur) setErreur(String(rep.erreur))
    else void charger()
  }

  async function preparerRapport(e: ElementAgenda) {
    setInfo('')
    const rep = await app.DocumentsOutil('rapport-preparer', {
      semaine_debut: e.semaine_debut,
    })
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return
    }
    if (rep.existe) {
      setInfo(String(rep.message ?? 'Rapport déjà fait.'))
      void charger()
      return
    }
    if (rep.message) setInfo(String(rep.message))
    if (rep.brouillon?.id && surOuvrirBrouillon) {
      surOuvrirBrouillon(String(rep.brouillon.id))
    }
  }

  async function repeterRythme() {
    if (!propositionRythme) return
    const rep = await app.AgendaOutil('ecrire', {
      element: {
        id: propositionRythme.element_id,
        repetition: {
          frequence: 'semaine', fin: '',
          intervalle: propositionRythme.intervalle,
        },
      },
      portee: 'tous',
    })
    if (rep.erreur) setErreur(String(rep.erreur))
    else {
      setInfo(`« ${propositionRythme.titre} » se répétera `
        + `${propositionRythme.intervalle === 2 ? 'une semaine sur deux' : 'chaque semaine'}`
        + ` le ${propositionRythme.jour}.`)
      setPropositionRythme(null)
      void charger()
    }
  }

  async function refuserRythme() {
    if (!propositionRythme) return
    await app.AgendaOutil('rythme-refuser', {
      titre: propositionRythme.titre,
    })
    setPropositionRythme(null)
  }

  function ouvrirElement(e: ElementAgenda) {
    if (e.source === 'document') {
      ouvrirDocumentAuto(e)
      return
    }
    if (e.source === 'rapport-semaine') {
      void preparerRapport(e)
      return
    }
    if (e.source === 'contrat-fiche') {
      void preparerFicheContrat(e)
      return
    }
    if (e.source?.startsWith('contrat-')) {
      setErreur('Date de contrat : règle-la dans Documents > Contrats, elle suivra.')
      return
    }
    if (estAutomatique(e)) {
      setErreur('Échéance automatique : règle-la à sa source (devis, suivi ou certification), elle suivra.')
      return
    }
    if (e.source === 'tache') {
      setErreur('Tâche datée : modifie-la dans l’onglet Tâches.')
      return
    }
    setErreur(''); setBrouillon(brouillonDe(e)); setPortee(null)
  }

  function ajouter(date: string, heure?: string) {
    setErreur('')
    setBrouillon({ ...brouillonVide(date, rappelsDefaut), ...(heure ? { heure } : {}) })
    setPortee(null)
  }

  // Dans le programme du jour : fin, lieu, répétition et note en plus.
  function details(e: ElementAgenda): string {
    const fin = new Date(e.debut.slice(0, 16))
    fin.setMinutes(fin.getMinutes() + (e.duree_minutes || 0))
    const deux = (n: number) => String(n).padStart(2, '0')
    return [
      !e.journee_entiere && e.duree_minutes > 0
        && `Jusqu’à ${heureFr(`T${deux(fin.getHours())}:${deux(fin.getMinutes())}`, false)}`,
      e.lieu && `Lieu : ${e.lieu}`,
      e.repete && 'Se répète',
      e.important && 'Important',
      e.document && `Document : ${e.document}`,
      e.note,
    ].filter(Boolean).join('\n')
  }

  function ligne(e: ElementAgenda) {
    return (
      <li
        key={`${e.id}-${e.occurrence}`}
        className={`agenda-element${e.en_retard ? ' en-retard' : ''}${e.statut !== 'a_faire' ? ' termine' : ''}`}
        draggable={!estAutomatique(e)}
        onDragStart={() => { glisse.current = e }}
      >
        <button
          type="button"
          className="agenda-element-bouton"
          onClick={() => ouvrirElement(e)}
          aria-label={`Modifier : ${e.titre}`}
        >
          <span className="agenda-heure">{heureFr(e.debut, e.journee_entiere)}</span>
          <span className="agenda-titre">{e.titre}</span>
          {e.client && <span className="agenda-client">{e.client}</span>}
          {e.conflit && <span className="agenda-conflit">conflit</span>}
          {e.statut_affiche !== 'À faire' && (
            <span className="agenda-statut">{e.statut_affiche}</span>
          )}
          {estAutomatique(e) && (
            <span className="agenda-statut">automatique</span>
          )}
          {e.type_rdv === 'intervention' && (
            <span className="agenda-statut">Intervention</span>
          )}
          {e.type_rdv === 'visite' && (
            <span className="agenda-statut">Visite</span>
          )}
        </button>
        {e.source === 'document' && (
          <button type="button" className="agenda-action-auto"
            onClick={() => void pasBesoin(e)}>
            Pas besoin
          </button>
        )}
        {e.source === 'contrat-visite' && (
          <>
            <button type="button" className="agenda-action-auto"
              onClick={() => mettreDansAgenda(e)}>
              Mettre dans l’agenda
            </button>
            <button type="button" className="agenda-action-auto"
              onClick={() => void preparerFicheContrat(e)}>
              Préparer la fiche
            </button>
          </>
        )}
        {e.source === 'contrat-fiche' && (
          <button type="button" className="agenda-action-auto"
            onClick={() => void preparerFicheContrat(e)}>
            Préparer la fiche
          </button>
        )}
        {e.source === 'rapport-semaine' && (
          <button type="button" className="agenda-action-auto"
            onClick={() => void preparerRapport(e)}>
            Préparer
          </button>
        )}
        {!estAutomatique(e) && (
          <button
            type="button"
            className="bouton-oublier"
            aria-label={`Supprimer : ${e.titre}`}
            onClick={() => setASupprimer(e)}
          >
            ✕
          </button>
        )}
      </li>
    )
  }

  const choisi = jourISO(ancre)
  const programme = parJour.get(choisi) ?? []
  const feriesChoisis = feriesDu(choisi)
  const allerMois = (premier: Date) => {
    setAncre(premier)
    choisirVue('mois')
  }
  const actions = {
    surChoisir: setAncre,
    surAjouter: ajouter,
    surOuvrir: ouvrirElement,
    surPrendre: (e: ElementAgenda) => { glisse.current = e },
    surDeposer: (jour: Date, heure?: string) => void deposer(jour, heure),
  }

  return (
    <div ref={page} className={`contenu-panneau panneau-agenda${brouillon ? ' avec-volet' : ''}`}>
      <div className="agenda-corps">
      <div className="agenda-barre" role="toolbar" aria-label="Vues de l'agenda">
        {VUES.map(([cle, nom]) => (
          <button
            key={cle}
            type="button"
            aria-pressed={vueEffective === cle}
            className={vueEffective === cle ? 'actif' : undefined}
            onClick={() => choisirVue(cle)}
          >
            {nom}
          </button>
        ))}
        <span className="agenda-periode">{titrePeriode(vueEffective, ancre)}</span>
        {vueEffective !== 'liste' && (
          <span className="agenda-nav">
            <button type="button" onClick={() => naviguer(-1)} aria-label="Période précédente">‹</button>
            <button type="button" onClick={() => setAncre(new Date())}>Aujourd'hui</button>
            <button type="button" onClick={() => naviguer(1)} aria-label="Période suivante">›</button>
          </span>
        )}
        <button
          type="button"
          className="bouton-panneau"
          onClick={() => ajouter(vueEffective === 'liste' ? aujourdhui : jourISO(ancre))}
        >
          Ajouter
        </button>
      </div>
      {erreur && <p className="rappel-erreur" role="alert">{erreur}</p>}
      {info && <p className="agenda-info" role="status">{info}</p>}
      {propositionRythme && (
        <p className="agenda-info" role="status">
          Tu ajoutes souvent « {propositionRythme.titre} » le{' '}
          {propositionRythme.jour}
          {propositionRythme.intervalle === 2 ? ', une semaine sur deux' : ''}.
          Tu veux que je le répète ?{' '}
          <button type="button" onClick={() => void repeterRythme()}>
            Répéter
          </button>{' '}
          <button type="button" onClick={() => void refuserRythme()}>
            Non
          </button>
        </p>
      )}
      {deplace && (
        <p className="agenda-annuler" role="status">
          « {deplace.element.titre} » déplacé.{' '}
          <button type="button" onClick={() => void annulerDeplacement()}>
            Annuler
          </button>
        </p>
      )}

      {vueEffective === 'liste' ? (
        <>
          {occurrences.length === 0 && (
            <p className="panneau-vide">Rien dans ton agenda pour l'instant.</p>
          )}
          <MenuAfficher etat={etatListe} libelle="Affichage de l'agenda" />
          <ul className="agenda-liste">
            {etatListe.affiches.map((e) => (
              <li key={`${e.id}-${e.occurrence}`} className="agenda-liste-ligne">
                <span className="agenda-liste-date">{dateFr(e.debut)}</span>
                <ul>{ligne(e)}</ul>
              </li>
            ))}
          </ul>
          <BarrePages etat={etatListe} libelle="Pages de l'agenda" />
        </>
      ) : (
        <div className="cal">
          <div className="cal-filtres" role="group" aria-label="Genres montrés">
            {CATEGORIES.map(([cle, nom]) => (
              <button key={cle} type="button" className={`cal-${cle}`}
                aria-pressed={!caches.includes(cle)}
                onClick={() => setCaches((c) => c.includes(cle)
                  ? c.filter((x) => x !== cle) : [...c, cle])}>
                <i aria-hidden="true" />{nom}
              </button>
            ))}
          </div>
          <div className={`cal-dispo${vueEffective === 'annee' ? ' cal-large' : ''}`}>
            {vueEffective === 'annee' ? (
              <VueAnnee ancre={ancre} parJour={parJour}
                surChoisir={setAncre} surMois={allerMois} />
            ) : vueEffective === 'mois' ? (
              <VueMois ancre={ancre} parJour={parJour} {...actions} />
            ) : (
              <GrilleHeures key={vueEffective} jours={fenetre.jours} ancre={ancre}
                parJour={parJour} {...actions} />
            )}
            <aside className="cal-cote" aria-label="Programme du jour choisi">
              <section>
                <h3>{dateFr(choisi)} <small>semaine {numeroSemaine(ancre)}</small></h3>
                {feriesChoisis.map((f) => (
                  <p key={f.nom} className="cal-annonce">
                    <b>Jour férié : {f.nom}</b>
                    {f.estime && <small>Date prévue, à confirmer par le gouvernement.</small>}
                  </p>
                ))}
                {programme.length === 0 ? (
                  <p className="cal-details">Rien de prévu ce jour.</p>
                ) : (
                  <ul className="cal-programme">
                    {programme.map((e) => (
                      <li key={`${e.id}-${e.occurrence}`}>
                        <ul>{ligne(e)}</ul>
                        {details(e) && <p className="cal-details">{details(e)}</p>}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
              {(vueEffective === 'semaine' || vueEffective === 'jour') && (
                <section>
                  <MiniMois mois={ancre} choisi={choisi} parJour={parJour}
                    surChoisir={setAncre} surMois={allerMois} />
                </section>
              )}
              <section className="cal-feries">
                <h3>Prochains jours fériés</h3>
                {prochainsFeries(aujourdhui, 5).map((f) => (
                  <button key={f.date + f.nom} type="button"
                    onClick={() => setAncre(new Date(`${f.date}T12:00:00`))}>
                    <b>{f.date.split('-').reverse().join('/')}</b>
                    <span>{f.nom}{f.estime && <small> (à confirmer)</small>}</span>
                  </button>
                ))}
              </section>
            </aside>
          </div>
        </div>
      )}

      </div>
      {brouillon && (
        <form className="agenda-formulaire agenda-volet" onSubmit={enregistrer}>
          <h3>{brouillon.id ? 'Modifier' : 'Ajouter'}</h3>
          <label>
            Genre
            <select
              value={brouillon.genre}
              onChange={(e) => setBrouillon({ ...brouillon, genre: e.target.value })}
            >
              <option value="rendez-vous">Rendez-vous</option>
              <option value="echeance">Échéance</option>
            </select>
          </label>
          {brouillon.genre === 'rendez-vous' && (
            <>
              <label>
                Type
                <select
                  value={brouillon.type_rdv}
                  onChange={(e) => setBrouillon({ ...brouillon, type_rdv: e.target.value })}
                >
                  <option value="autre">Autre</option>
                  <option value="intervention">Intervention</option>
                  <option value="visite">Visite</option>
                </select>
              </label>
              {brouillon.type_rdv !== 'autre' && (
                <label className="agenda-case">
                  <input
                    type="checkbox"
                    checked={brouillon.rapport_demande}
                    onChange={(e) => setBrouillon({ ...brouillon, rapport_demande: e.target.checked })}
                  />
                  Rapport demandé
                </label>
              )}
            </>
          )}
          <label>
            Titre
            <input
              value={brouillon.titre}
              maxLength={200}
              autoFocus
              onChange={(e) => setBrouillon({ ...brouillon, titre: e.target.value })}
            />
          </label>
          <label>
            Date
            <input
              type="date"
              value={brouillon.date}
              onChange={(e) => setBrouillon({ ...brouillon, date: e.target.value })}
            />
          </label>
          <label className="agenda-case">
            <input
              type="checkbox"
              checked={brouillon.journee_entiere}
              onChange={(e) => setBrouillon({ ...brouillon, journee_entiere: e.target.checked })}
            />
            Journée entière
          </label>
          {!brouillon.journee_entiere && (
            <>
              <label>
                Heure
                <input
                  type="time"
                  value={brouillon.heure}
                  onChange={(e) => setBrouillon({ ...brouillon, heure: e.target.value })}
                />
              </label>
              <label>
                Durée (minutes)
                <input
                  type="number"
                  min={0}
                  max={10080}
                  value={brouillon.duree_minutes}
                  onChange={(e) => setBrouillon({ ...brouillon, duree_minutes: Number(e.target.value) })}
                />
              </label>
            </>
          )}
          <label>
            Lieu
            <input value={brouillon.lieu} maxLength={200}
              onChange={(e) => setBrouillon({ ...brouillon, lieu: e.target.value })} />
          </label>
          <label>
            Client
            <input value={brouillon.client} maxLength={200} list="agenda-clients"
              onChange={(e) => setBrouillon({ ...brouillon, client: e.target.value })} />
            <datalist id="agenda-clients">
              {clients.map((c) => <option key={c} value={c} />)}
            </datalist>
          </label>
          <label>
            Priorité
            <select value={brouillon.priorite}
              onChange={(e) => setBrouillon({ ...brouillon, priorite: e.target.value })}>
              <option value="basse">Basse</option>
              <option value="normale">Normale</option>
              <option value="haute">Haute</option>
            </select>
          </label>
          <label className="agenda-case">
            <input type="checkbox" checked={brouillon.important}
              onChange={(e) => setBrouillon({ ...brouillon, important: e.target.checked })} />
            Important (alerte même pendant les heures de silence)
          </label>
          <label>
            Note
            <textarea value={brouillon.note} maxLength={2000} rows={3}
              onChange={(e) => setBrouillon({ ...brouillon, note: e.target.value })} />
          </label>
          <label>
            Document lié
            <input value={brouillon.document} maxLength={300} list="agenda-documents"
              onChange={(e) => setBrouillon({ ...brouillon, document: e.target.value })} />
            <datalist id="agenda-documents">
              {documents.map((d) => <option key={d} value={d} />)}
            </datalist>
          </label>
          <fieldset>
            <legend>Rappels</legend>
            <label className="agenda-case">
              <input type="checkbox" checked={brouillon.veille}
                onChange={(e) => setBrouillon({ ...brouillon, veille: e.target.checked })} />
              La veille à
              <input type="time" value={brouillon.veille_heure} aria-label="Heure de la veille"
                onChange={(e) => setBrouillon({ ...brouillon, veille_heure: e.target.value })} />
            </label>
            {brouillon.journee_entiere ? (
              <p className="agenda-info">
                Journée entière : pas de rappel « minutes avant »,
                seulement la veille et le point du matin.
              </p>
            ) : (
              <label>
                Minutes avant (vide = aucun)
                <input type="number" min={0} value={brouillon.minutes_avant}
                  onChange={(e) => setBrouillon({ ...brouillon, minutes_avant: e.target.value })} />
              </label>
            )}
          </fieldset>
          <label>
            Répétition
            <select value={brouillon.repetition}
              onChange={(e) => setBrouillon({ ...brouillon, repetition: e.target.value })}>
              <option value="">Aucune</option>
              <option value="jour">Chaque jour</option>
              <option value="semaine">Chaque semaine</option>
              <option value="mois">Chaque mois</option>
              <option value="annee">Chaque année</option>
            </select>
          </label>
          {brouillon.repetition === 'semaine' && (
            <label>
              Rythme
              <select
                value={brouillon.intervalle}
                onChange={(e) => setBrouillon({ ...brouillon, intervalle: Number(e.target.value) })}
              >
                <option value={1}>Chaque semaine</option>
                <option value={2}>Une semaine sur deux</option>
              </select>
            </label>
          )}
          {brouillon.repetition && (
            <label>
              Répétition jusqu'au (vide = sans fin)
              <input type="date" value={brouillon.repetition_fin}
                onChange={(e) => setBrouillon({ ...brouillon, repetition_fin: e.target.value })} />
            </label>
          )}
          <label>
            Statut
            <select value={brouillon.statut}
              onChange={(e) => setBrouillon({ ...brouillon, statut: e.target.value })}>
              <option value="a_faire">À faire</option>
              <option value="fait">Fait</option>
              <option value="annule">Annulé</option>
            </select>
          </label>
          {portee === 'choisir' && (
            <fieldset>
              <legend>Modifier la répétition</legend>
              {[['un', 'Celui-ci'], ['suivants', 'Celui-ci et les suivants'],
                ['tous', 'Tous']].map(([cle, nom]) => (
                <label key={cle} className="agenda-case">
                  <input type="radio" name="portee" value={cle}
                    onChange={() => setPortee(cle ?? null)} />
                  {nom}
                </label>
              ))}
            </fieldset>
          )}
          <div className="volet-boutons">
            <button type="submit" className="bouton-panneau"
              disabled={!brouillon.titre.trim() || portee === 'choisir'}>
              Enregistrer
            </button>
            <button type="button" onClick={() => { setBrouillon(null); setPortee(null) }}>
              Annuler
            </button>
          </div>
        </form>
      )}

      {deplacementAttente && (
        <div className="agenda-portee" role="alertdialog"
          aria-label="Déplacer la répétition">
          <p>Déplacer la répétition :</p>
          <div className="volet-boutons">
            {([
              ['un', 'Celui-ci'],
              ['suivants', 'Celui-ci et les suivants'],
              ['tous', 'Tous'],
            ] as const).map(([cle, nom]) => (
              <button key={cle} type="button"
                onClick={() => {
                  const { element, jour, heure } = deplacementAttente
                  setDeplacementAttente(null)
                  void appliquerDeplacement(element, jour, cle, heure)
                }}>
                {nom}
              </button>
            ))}
            <button type="button" autoFocus
              onClick={() => setDeplacementAttente(null)}>
              Non
            </button>
          </div>
        </div>
      )}
      {aSupprimer && !porteeSuppression && (
        <Question
          titre="Supprimer ?"
          texte={`« ${aSupprimer.titre} » (${dateFr(aSupprimer.debut)}) sera supprimé.`}
          danger
          surReponse={(reponse) => {
            if (reponse !== 'oui') { setASupprimer(null); return }
            if (aSupprimer.repete) setPorteeSuppression('choisir')
            else void supprimer(aSupprimer, 'tous')
          }}
        />
      )}
      {aSupprimer && porteeSuppression && (
        <div className="agenda-portee" role="alertdialog" aria-label="Supprimer la répétition">
          <p>Supprimer la répétition :</p>
          <div className="volet-boutons">
            <button type="button" autoFocus
              onClick={() => { setPorteeSuppression(null); void supprimer(aSupprimer, 'un') }}>
              Celui-ci
            </button>
            <button type="button"
              onClick={() => { setPorteeSuppression(null); void supprimer(aSupprimer, 'suivants') }}>
              Celui-ci et les suivants
            </button>
            <button type="button"
              onClick={() => { setPorteeSuppression(null); void supprimer(aSupprimer, 'tous') }}>
              Tous
            </button>
            <button type="button"
              onClick={() => { setPorteeSuppression(null); setASupprimer(null) }}>
              Non
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
