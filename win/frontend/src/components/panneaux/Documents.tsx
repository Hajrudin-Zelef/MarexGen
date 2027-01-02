// Lot 18-2 (patch A) : volet Documents — nouveau (5 types), formulaire
// à gauche construit depuis le modèle, aperçu A4 à droite mis à jour
// pendant la saisie, tableaux (ajouter/retirer/déplacer/copier, totaux
// en direct), brouillon automatique, obligatoires signalés, Générer
// Word/PDF/Excel (devis), Demander à SAM (proposé avant acceptation),
// liste avec recherche et filtres, clients proposés, nos produits.
// Mêmes données que SAM : un document commencé avec SAM s'ouvre ici.
// Le Tableur arrive au patch B : sa place est dans la navigation.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import { app } from '../../wails'
import { signalerAgenda } from '../../agenda'
import type { Fichier } from '../../pieces'
import {
  appliquerOperationLigne,
  champsManquants,
  demandeSamPourChamp,
  donneesNouvelles,
  ecrireChemin,
  estContrat,
  excelDisponible,
  formaterMontant,
  LIBELLES_ETAT_CONTRAT,
  ligneVideTableau,
  lireChemin,
  lireEtatContrat,
  lireProblemes,
  optionsChamp,
  releveCompteur,
  totauxDevis,
  TYPES_DOCUMENTS,
  type Donnees,
  type EtatContrat,
  type ProblemesValidation,
  type SchemaFormulaire,
} from '../../documents'
import IconeFichier, {
  IconeCorbeille,
  IconeCrayon,
  IconeDupliquer,
  IconeImprimerVierge,
  IconeOeil,
} from '../IconeFichier'
import {
  BarrePages,
  BoutonCorbeille,
  ChoixAffichage,
  QuestionSuppression,
  useListe,
} from '../Listes'
import { correspondRecherche, formaterTaille } from '../../listes'
import type { EtatSam } from './TableurPanneaux'
import { ONGLETS_DOCUMENTS, ecrireOnglet, lireOnglet } from '../../navigation'
import type { OngletDocuments } from '../../navigation'
import Suivi from './Suivi'
import Tableur from './Tableur'
import Contrats from './Contrats'
import Prix, { type LigneDevisPrix } from './Prix'
import SignatureCachet from './SignatureCachet'
import EditeurModeles from './EditeurModeles'
import PageDeGarde from './documents-dessins'
import { Fond, Icone, Ondes } from './monpc-dessins'
import { useEffetsMonPC, useEntree, useGlissement } from './monpc-effets'
import './monpc.css'
import './monpc-effets.css'
import './documents.css'
import './logo-site.css'

interface Props {
  visible: boolean
  surLireDocument: (f: Fichier) => void
  surOuvrirAvec: (f: Fichier) => void
  surAfficherDossier: (f: Fichier) => void
  // rester : la réponse s'affiche dans la page, sans aller au chat.
  surDemanderSam: (texte: string, rester?: boolean) => boolean | void
  etatSam?: EtatSam
  propositionSam: string | null
  // Lot 18-4 B : document prérempli ou brouillon rapport, depuis l'agenda.
  demandeExterne?: {
    cle: number; type: string
    donnees?: Record<string, unknown>; brouillonId?: string
    document?: Record<string, unknown> // lot 19-37 : document récent de l'accueil
  } | null
  surPropositionSamTraitee: () => void
  // Lot 18-5 B : visite de contrat mise dans l'agenda (formulaire rempli).
  surMettreAgenda?: (visite: Record<string, unknown>) => void
}

// Lot 18-6 : 11 types (contrats, devis de contrat, planning, relevé,
// fiche technique en plus des 5 d'origine), même formulaire construit
// depuis le modèle.
const TYPES = TYPES_DOCUMENTS

// Petit menu de la page, même barre que « Mon PC ».
type PageListe = 'nouveau' | 'liste' | 'brouillons'
type Entree = PageListe | 'contrats' | 'suivi' | 'prix' | 'tableur' | 'modeles' | 'signature'
const MENU: Array<[Entree, string, string]> = [
  ['nouveau', 'Nouveau', 'nouveau'],
  ['liste', 'Documents', 'documents'],
  ['brouillons', 'Brouillons', 'brouillons'],
  ['contrats', 'Contrats', 'contrats'],
  ['suivi', 'Suivi annuel', 'annee'],
  ['prix', 'Prix', 'prix'],
  ['tableur', 'Tableur', 'tableur'],
  ['modeles', 'Modèles', 'modeles'],
  ['signature', 'Signature', 'signature'],
]

// Cartes de « Nouveau » : type, groupe, petite précision.
// 'rapport_semaine' n'est pas un type : c'est le rapport préparé par SAM.
const GROUPES = ['Tous', 'Interventions', 'Commercial', 'Contrats', 'Rapports']
const CARTES: Array<[string, string, string?]> = [
  ['intervention', 'Interventions'],
  ['visite', 'Interventions'],
  ['devis', 'Commercial'],
  ['devis_contrat', 'Commercial'],
  ['fiche_technique', 'Commercial'],
  ['contrat_maintenance', 'Contrats'],
  ['contrat_location', 'Contrats'],
  ['planning', 'Contrats'],
  ['releve', 'Contrats'],
  ['rapport_semaine', 'Rapports', 'Rempli tout seul'],
  ['rapport', 'Rapports', 'Vide'],
  ['reunion', 'Rapports'],
]
const NOMS: Record<string, string> = {
  ...Object.fromEntries(TYPES), rapport_semaine: 'Rapport de la semaine',
}
const groupeDe = (type: string) => CARTES.find(([t]) => t === type)?.[1]
const rang = (i: number) => ({ '--mp-i': Math.min(i, 14) }) as CSSProperties

function fichierDe(brut: any): Fichier | undefined {
  if (!brut?.id) return undefined
  return { id: brut.id, nom: brut.nom, taille: brut.taille, chemin: brut.chemin }
}

// Point 11 : date affichée 26/12/2026 (JJ/MM/AAAA), quelle que soit
// la forme reçue (AAAA-MM-JJ, ISO avec heure, déjà JJ/MM/AAAA).
export function formaterDateDocument(brut: unknown): string {
  const texte = String(brut ?? '').trim()
  const iso = /^(\d{4})-(\d{2})-(\d{2})/.exec(texte)
  if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}`
  return texte
}

// Point 11 : bouton carré icône seule de la liste « Documents créés ».
// Nom en info-bulle immédiate au survol et au clavier, position fixe
// bornée à l'écran (jamais coupée par un bord), aria-label complet.
function BoutonIconeListe({
  nom,
  onClick,
  children,
}: {
  nom: string
  onClick: () => void
  children: React.ReactNode
}) {
  const [bulle, setBulle] = useState<{ x: number; y: number; dessous: boolean } | null>(null)
  const montrerBulle = (e: React.SyntheticEvent<HTMLButtonElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const x = Math.min(
      Math.max(r.left + r.width / 2, 76),
      Math.max(76, window.innerWidth - 76),
    )
    const dessous = r.top < 56
    setBulle({ x, y: dessous ? r.bottom + 6 : r.top - 6, dessous })
  }
  return (
    <button
      type="button"
      className="documents-bouton documents-bouton-icone"
      aria-label={nom}
      onClick={onClick}
      onMouseEnter={montrerBulle}
      onMouseLeave={() => setBulle(null)}
      onFocus={montrerBulle}
      onBlur={() => setBulle(null)}
    >
      {children}
      {bulle && (
        <span
          className="documents-infobulle"
          role="tooltip"
          style={{
            left: bulle.x,
            top: bulle.y,
            transform: `translate(-50%, ${bulle.dessous ? '0' : '-100%'})`,
          }}
        >
          {nom}
        </span>
      )}
    </button>
  )
}

// Fonction stable : ne défile qu'à l'apparition, pas à chaque frappe.
const montrer = (el: HTMLElement | null) => el?.scrollIntoView?.({ block: 'nearest' })

// Les marges du document (@page) n'existent qu'à l'impression : même blanc à l'écran.
// La page est rendue à sa vraie largeur A4 (210 mm) puis réduite à la
// taille du panneau par transform : aucun mot coupé (« Qté », « jusqu'au »).
const MARGES_APERCU = '<style>@media screen{body{padding:10mm!important;box-sizing:border-box}}</style>'
export const LARGEUR_A4_PX = 794 // 210 mm à 96 dpi
export const HAUTEUR_A4_PX = 1123 // 297 mm

function ApercuA4({ html }: { html: string }) {
  const zoneRef = useRef<HTMLDivElement>(null)
  const [largeur, setLargeur] = useState(LARGEUR_A4_PX)
  useEffect(() => {
    const zone = zoneRef.current
    if (!zone) return
    const mesurer = () => setLargeur(zone.clientWidth || LARGEUR_A4_PX)
    mesurer()
    if (typeof ResizeObserver === 'undefined') return
    const observateur = new ResizeObserver(mesurer)
    observateur.observe(zone)
    return () => observateur.disconnect()
  }, [])
  const echelle = Math.min(1, largeur / LARGEUR_A4_PX)
  return (
    <div className="documents-apercu-zone" ref={zoneRef}>
      <div
        className="documents-apercu-page"
        style={{ width: LARGEUR_A4_PX * echelle, height: HAUTEUR_A4_PX * echelle }}
      >
        <iframe
          title="Aperçu A4 du document"
          sandbox=""
          srcDoc={html && html + MARGES_APERCU}
          style={{
            width: LARGEUR_A4_PX,
            height: HAUTEUR_A4_PX,
            transform: `scale(${echelle})`,
          }}
        />
      </div>
    </div>
  )
}


// Lot 18-2 G : miniature d'un document créé, demandée seulement quand
// l'affichage Miniatures est choisi et la carte devient visible.
// Gardée en cache mémoire (jamais au démarrage, jamais sur le disque :
// une miniature signée contient l'image de la signature). Une
// demande à la fois, 60 gardées au plus : la mémoire reste légère.
const cacheMiniatures = new Map<string, string>()
let fileMiniatures: Promise<void> = Promise.resolve()
function demanderMiniature(cle: string, cheminJson: string): Promise<string> {
  const enCache = cacheMiniatures.get(cle)
  if (enCache) return Promise.resolve(enCache)
  let resultat = ''
  const tache = async () => {
    const r = await app.DocumentsOutil('document-miniature', {
      chemin_json: cheminJson,
    })
    if (r.html) {
      resultat = r.html
      cacheMiniatures.set(cle, r.html)
      if (cacheMiniatures.size > 60) cacheMiniatures.delete(cacheMiniatures.keys().next().value!)
    }
  }
  fileMiniatures = fileMiniatures.then(tache, tache)
  return fileMiniatures.then(() => resultat)
}

function MiniatureDocument({ doc }: { doc: any }) {
  const cle = `${doc.chemin_json}|${doc.cree_le ?? ''}|${doc.taille ?? ''}`
  const [html, setHtml] = useState(() => cacheMiniatures.get(cle) ?? '')
  const [echec, setEchec] = useState(false)
  const zone = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (html) return
    let vivant = true
    const charger = () => {
      void demanderMiniature(cle, doc.chemin_json).then((h) => {
        if (!vivant) return
        if (h) setHtml(h)
        else setEchec(true)
      })
    }
    const element = zone.current
    if (!element || typeof IntersectionObserver === 'undefined') {
      charger()
      return () => {
        vivant = false
      }
    }
    const observateur = new IntersectionObserver(
      (entrees) => {
        if (entrees.some((e) => e.isIntersecting)) {
          observateur.disconnect()
          charger()
        }
      },
      { rootMargin: '200px' },
    )
    observateur.observe(element)
    return () => {
      vivant = false
      observateur.disconnect()
    }
  }, [cle, doc.chemin_json, html])
  return (
    <div className="liste-miniature-image" ref={zone}>
      {html ? (
        <div style={{ width: 175, height: 190, overflow: 'hidden', flex: 'none' }}>
          <iframe
            title={`Miniature de ${doc.titre}`}
            sandbox=""
            srcDoc={html + MARGES_APERCU}
            style={{
              width: LARGEUR_A4_PX,
              height: HAUTEUR_A4_PX,
              transform: 'scale(0.22)',
              transformOrigin: 'top left',
              border: 0,
              pointerEvents: 'none',
              display: 'block',
            }}
          />
        </div>
      ) : (
        <span>{echec ? 'Aperçu indisponible' : 'Aperçu…'}</span>
      )}
    </div>
  )
}

export default function Documents({
  visible,
  surLireDocument,
  surOuvrirAvec,
  surAfficherDossier,
  surDemanderSam,
  etatSam,
  propositionSam,
  demandeExterne,
  surPropositionSamTraitee,
  surMettreAgenda,
}: Props) {
  // Point 12 : dernier onglet retrouvé après redémarrage ; Suivi et
  // Tableur restent montés une fois ouverts (état conservé).
  const [onglet, setOnglet] = useState<OngletDocuments>(() =>
    lireOnglet('documents', ONGLETS_DOCUMENTS, 'documents'),
  )
  const [contratsMonte, setContratsMonte] = useState(onglet === 'contrats')
  const [suiviMonte, setSuiviMonte] = useState(onglet === 'suivi')
  const [prixMonte, setPrixMonte] = useState(onglet === 'prix')
  const [tableurMonte, setTableurMonte] = useState(onglet === 'tableur')
  const changerOnglet = (nouveau: OngletDocuments) => {
    setOnglet(nouveau)
    ecrireOnglet('documents', nouveau)
    if (nouveau === 'contrats') setContratsMonte(true)
    if (nouveau === 'suivi') setSuiviMonte(true)
    if (nouveau === 'prix') setPrixMonte(true)
    if (nouveau === 'tableur') setTableurMonte(true)
  }
  const [demandeTableur, setDemandeTableur] = useState(false)
  const [vue, setVue] = useState<PageListe | 'edition' | 'signature' | 'modeles'>('nouveau')
  // Retour de la page Signature : on revient où on était (la saisie en
  // cours n'est pas perdue) et on relit la présence signature/cachet.
  const [vueAvantSignature, setVueAvantSignature] =
    useState<PageListe | 'edition'>('nouveau')
  // Page d'où un document a été ouvert : « Retour » y ramène.
  const [vueAvantEdition, setVueAvantEdition] = useState<PageListe>('nouveau')
  const [groupe, setGroupe] = useState('Tous')
  const [rechercheBrouillons, setRechercheBrouillons] = useState('')
  const [filtresOuverts, setFiltresOuverts] = useState(false)
  const corps = useRef<HTMLDivElement | null>(null)
  const menu = useRef<HTMLElement | null>(null)
  const volet = useRef<HTMLDivElement | null>(null)
  const numeroListe = useRef(0)
  const ouvrirSignature = () => {
    setVueAvantSignature(vue === 'modeles' ? vueAvantModeles : vue === 'signature' ? vueAvantSignature : vue)
    setVue('signature')
  }
  // Lot 18-1 B : éditeur de modèles A4, toute la place du volet.
  const [vueAvantModeles, setVueAvantModeles] =
    useState<PageListe | 'edition'>('nouveau')
  const ouvrirModeles = () => {
    setVueAvantModeles(vue === 'signature' ? vueAvantSignature : vue === 'modeles' ? vueAvantModeles : vue)
    setVue('modeles')
  }
  const fermerSignature = () => {
    setVue(vueAvantSignature)
    void app.DocumentsOutil('signature-cachet-lire', {}).then((etat) => {
      if (!etat.erreur) {
        setSignaturePresente({
          signature: Boolean(etat.signature?.present),
          cachet: Boolean(etat.cachet?.present),
        })
      }
    })
  }
  const [message, setMessage] = useState('')
  const [occupe, setOccupe] = useState(false)
  // Liste
  const [liste, setListe] = useState<any>(null)
  const [brouillons, setBrouillons] = useState<any[]>([])
  const [recherche, setRecherche] = useState('')
  const [filtreType, setFiltreType] = useState('')
  const [filtreClient, setFiltreClient] = useState('')
  const [filtreAnnee, setFiltreAnnee] = useState('')
  // Lot 18-2 G : tri, et suppression en attente de réponse Oui / Non.
  const [triDocs, setTriDocs] = useState('recents')
  const [triProduits, setTriProduits] = useState('site')
  const [suppression, setSuppression] = useState<{
    genre: 'document' | 'brouillon' | 'produit'
    nom: string
    avertissement: string
    doc?: any
    brouillon?: any
    produit?: any
  } | null>(null)
  // Édition
  const [typeDoc, setTypeDoc] = useState('')
  const [schema, setSchema] = useState<SchemaFormulaire | null>(null)
  const [donnees, setDonnees] = useState<Donnees>({})
  const [base, setBase] = useState('')
  const [brouillonId, setBrouillonId] = useState('')
  const [versionBrouillon, setVersionBrouillon] = useState<number | null>(null)
  const [conflit, setConflit] = useState<any>(null)
  const [apercu, setApercu] = useState('')
  const [clients, setClients] = useState<any[]>([])
  const [formats, setFormats] = useState({ word: true, pdf: true, excel: false })
  // Lot 18-2 F : cases signature/cachet, décochées à chaque nouveau
  // document (nouveau, brouillon repris, nouvelle version, duplication).
  const [casesSignature, setCasesSignature] = useState({ signature: false, cachet: false })
  const [signaturePresente, setSignaturePresente] = useState<{ signature: boolean; cachet: boolean } | null>(null)
  const [resultat, setResultat] = useState<any>(null)
  // Lot 18-5 A : problèmes de validation du backend (bloquants avec
  // clic vers le champ, avertissements non bloquants) et état du
  // contrat à l'ouverture (validé/signé = lecture seule + avenant).
  const [problemes, setProblemes] =
    useState<ProblemesValidation>({ bloquants: [], avertissements: [] })
  const [etatOuverture, setEtatOuverture] = useState<EtatContrat>('brouillon')
  const [numeroOuverture, setNumeroOuverture] = useState('')
  const [propositionSuivi, setPropositionSuivi] = useState<any>(null)
  const [rechargerSuivi, setRechargerSuivi] = useState(0)
  const [cibleSam, setCibleSam] = useState<{ cle: string; libelle: string } | null>(null)
  const [prixAVerifier, setPrixAVerifier] = useState<any[]>([])
  // Nos produits
  const [motsProduit, setMotsProduit] = useState('')
  const [quantiteProduit, setQuantiteProduit] = useState(1)
  const [produits, setProduits] = useState<any>(null)
  const [cibleLigneProduit, setCibleLigneProduit] = useState<number | null>(null)
  const [demandeHtTtc, setDemandeHtTtc] = useState<any>(null)
  const [messageProduits, setMessageProduits] = useState('')
  const [rechercheProduits, setRechercheProduits] = useState(false)
  const minuteurApercu = useRef<number | undefined>(undefined)
  const minuteurBrouillon = useRef<number | undefined>(undefined)
  const donneesRef = useRef(donnees)
  const editionRef = useRef({ typeDoc, base, brouillonId, versionBrouillon })
  useEffect(() => {
    donneesRef.current = donnees
    editionRef.current = { typeDoc, base, brouillonId, versionBrouillon }
  })

  // Lot 18-2 G : affichage et pages de chaque liste du volet.
  // Recherche, filtre ou tri : retour à la page 1 (cleFiltre).
  const documentsTries = useMemo(() => {
    const docs = [...(liste?.documents ?? [])]
    if (triDocs === 'nom')
      docs.sort((a, b) => String(a.titre).localeCompare(String(b.titre), 'fr'))
    else if (triDocs === 'client')
      docs.sort((a, b) =>
        String(a.client).localeCompare(String(b.client), 'fr'),
      )
    else if (triDocs === 'taille')
      docs.sort((a, b) => (b.taille ?? 0) - (a.taille ?? 0))
    return docs
  }, [liste, triDocs])
  const etatDocs = useListe('documents', documentsTries, {
    miniatures: true,
    cleFiltre: `${recherche}|${filtreType}|${filtreClient}|${filtreAnnee}|${triDocs}`,
  })
  const brouillonsFiltres = useMemo(
    () =>
      brouillons.filter((b) =>
        correspondRecherche(
          `${b.nom_type} ${b.client ?? ''} ${b.objet ?? ''}`,
          rechercheBrouillons,
        ),
      ),
    [brouillons, rechercheBrouillons],
  )
  const etatBrouillons = useListe('brouillons', brouillonsFiltres, {
    cleFiltre: rechercheBrouillons,
  })
  const produitsTries = useMemo(() => {
    const listeProduits = [...(produits?.produits ?? [])]
    if (triProduits === 'prix-croissant')
      listeProduits.sort(
        (a, b) => (a.prix ?? Infinity) - (b.prix ?? Infinity),
      )
    else if (triProduits === 'prix-decroissant')
      listeProduits.sort((a, b) => (b.prix ?? -1) - (a.prix ?? -1))
    return listeProduits
  }, [produits, triProduits])
  const produitsAvecPhoto = produitsTries.some((p) => p.image)
  const etatProduits = useListe('produits', produitsTries, {
    miniatures: produitsAvecPhoto,
    cleFiltre: `${motsProduit}|${triProduits}|${produits?.date_lecture ?? ''}`,
  })

  // « Nouveau » montre les derniers documents, sans les filtres de la liste.
  const sansFiltre = vue === 'nouveau'
  const chargerListe = useCallback(async () => {
    const numero = ++numeroListe.current
    const [r, b, c] = await Promise.all([
      app.DocumentsOutil('liste', {
        recherche: sansFiltre ? '' : recherche,
        type: sansFiltre ? '' : filtreType,
        client: sansFiltre ? '' : filtreClient,
        annee: !sansFiltre && filtreAnnee ? Number(filtreAnnee) : undefined,
      }),
      app.DocumentsOutil('brouillons-lister', {}),
      app.DocumentsOutil('clients-lister', {}),
    ])
    if (numero !== numeroListe.current) return
    if (r.erreur) setMessage(r.erreur)
    else setListe(r)
    setBrouillons(b.brouillons ?? [])
    setClients(c.clients ?? [])
  }, [sansFiltre, recherche, filtreType, filtreClient, filtreAnnee])

  useEffect(() => {
    if (visible && (vue === 'nouveau' || vue === 'liste' || vue === 'brouillons')) void chargerListe() // oxlint-disable-line react/set-state-in-effect
  }, [visible, vue, chargerListe])

  // Lot 18-2 G : suppression après réponse « Oui » à la question.
  const confirmerSuppression = async () => {
    const cible = suppression
    setSuppression(null)
    if (!cible) return
    if (cible.genre === 'produit') {
      // Retirer de la liste affichée seulement : rien n'est supprimé
      // sur le site, ni dans le devis en cours.
      setProduits((r: any) =>
        r
          ? {
              ...r,
              produits: (r.produits ?? []).filter(
                (p: any) => p !== cible.produit,
              ),
            }
          : r,
      )
      return
    }
    setOccupe(true)
    const r =
      cible.genre === 'document'
        ? await app.DocumentsOutil('document-supprimer', {
            chemin_json: cible.doc.chemin_json,
            confirme: true,
          })
        : await app.DocumentsOutil('brouillon-supprimer', {
            id: cible.brouillon.id,
            confirme: true,
          })
    setOccupe(false)
    if (r.erreur) setMessage(r.erreur)
    else
      setMessage(
        cible.genre === 'document'
          ? `« ${cible.nom} » est dans la corbeille de Windows.`
          : `Brouillon « ${cible.nom} » supprimé.`,
      )
    void chargerListe()
  }

  // Numéro d'édition : une réponse tardive d'un autre document est ignorée.
  const edition = useRef(0)
  const numeroApercu = useRef(0)
  const donneesEnregistrees = useRef<Donnees | null>(null)
  const fileBrouillon = useRef<Promise<void>>(Promise.resolve())

  const majApercu = useCallback(async (type: string, d: Donnees, baseDoc: string, cases = { signature: false, cachet: false }) => {
    const numero = ++numeroApercu.current
    const r = await app.DocumentsOutil('apercu-donnees', {
      type,
      ...d,
      ...(baseDoc ? { _base: baseDoc } : {}),
      ...(cases.signature ? { _signature: true } : {}),
      ...(cases.cachet ? { _cachet: true } : {}),
    })
    if (numero !== numeroApercu.current) return
    if (r.html) setApercu(r.html)
    const lus = lireProblemes(r)
    if (lus.avertissements.length) {
      setProblemes((p) => ({ ...p, avertissements: lus.avertissements }))
    }
  }, [])

  // Un enregistrement à la fois : deux envois croisés donnaient deux
  // brouillons, ou un faux conflit avec soi-même. Rien de changé : rien écrit.
  const enregistrerBrouillon = useCallback((ecraser = false): Promise<void> => {
    const session = edition.current
    const tache = async () => {
      const e = editionRef.current
      const contenu = donneesRef.current
      if (session !== edition.current || !e.typeDoc) return
      if (!ecraser && contenu === donneesEnregistrees.current) return
      const r = await app.DocumentsOutil('brouillon-ecrire', {
        id: e.brouillonId || undefined,
        type: e.typeDoc,
        donnees: contenu,
        base: e.base,
        version_connue: e.versionBrouillon ?? undefined,
        ecraser,
      })
      if (session !== edition.current) return
      if (r.conflit) {
        setConflit(r.brouillon)
        return
      }
      if (r.brouillon) {
        donneesEnregistrees.current = contenu
        editionRef.current = {
          ...editionRef.current,
          brouillonId: r.brouillon.id,
          versionBrouillon: r.brouillon.version,
        }
        setBrouillonId(r.brouillon.id)
        setVersionBrouillon(r.brouillon.version)
        setConflit(null)
      } else if (r.erreur) setMessage(r.erreur)
    }
    fileBrouillon.current = fileBrouillon.current.then(tache, tache)
    return fileBrouillon.current
  }, [])

  // Saisie : aperçu et brouillon automatiques (différés, jamais bloquants).
  useEffect(() => {
    if (vue !== 'edition' || !typeDoc) return
    window.clearTimeout(minuteurApercu.current)
    minuteurApercu.current = window.setTimeout(() => {
      void majApercu(typeDoc, donneesRef.current, editionRef.current.base, casesSignature)
    }, 350)
    window.clearTimeout(minuteurBrouillon.current)
    minuteurBrouillon.current = window.setTimeout(() => {
      void enregistrerBrouillon()
    }, 900)
  }, [donnees, vue, typeDoc, majApercu, enregistrerBrouillon, casesSignature])

  const ouvrirEdition = async (
    type: string,
    d: Donnees,
    baseDoc: string,
    idBrouillon: string,
    version: number | null,
    prix: any[] = [],
    avenant = false,
  ) => {
    setOccupe(true)
    const r = await app.DocumentsOutil('formulaire', { type })
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    window.clearTimeout(minuteurBrouillon.current)
    edition.current += 1
    donneesEnregistrees.current = d // ouvrir sans rien changer : pas de brouillon
    donneesRef.current = d
    editionRef.current = {
      typeDoc: type,
      base: baseDoc,
      brouillonId: idBrouillon,
      versionBrouillon: version,
    }
    setCasesSignature({ signature: false, cachet: false })
    void app.DocumentsOutil('signature-cachet-lire', {}).then((etat) => {
      if (!etat.erreur) {
        setSignaturePresente({
          signature: Boolean(etat.signature?.present),
          cachet: Boolean(etat.cachet?.present),
        })
      }
    })
    setProblemes({ bloquants: [], avertissements: [] })
    // Verrouillé seulement si c'est le document créé qu'on ouvre : un
    // brouillon ou un avenant en cours reste modifiable.
    setEtatOuverture(
      estContrat(type) && baseDoc && !idBrouillon
        && !avenant
        ? lireEtatContrat(d)
        : 'brouillon',
    )
    setNumeroOuverture('')
    setFormats((f) => ({ ...f, excel: type === 'planning' }))
    setSchema(r as SchemaFormulaire)
    setTypeDoc(type)
    setDonnees(d)
    setBase(baseDoc)
    setBrouillonId(idBrouillon)
    setVersionBrouillon(version)
    setConflit(null)
    setResultat(null)
    setPrixAVerifier(prix)
    setProduits(null)
    if (vue === 'nouveau' || vue === 'liste' || vue === 'brouillons') setVueAvantEdition(vue)
    setVue('edition')
    void majApercu(type, d, baseDoc)
  }

  const nouveau = async (type: string) => {
    setOccupe(true)
    const r = await app.DocumentsOutil('formulaire', { type })
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    const aujourdhui = new Date().toISOString().slice(0, 10)
    await ouvrirEdition(type, donneesNouvelles(type, r as SchemaFormulaire, aujourdhui), '', '', null)
  }

  const ouvrirBrouillon = async (id: string) => {
    const r = await app.DocumentsOutil('brouillon-lire', { id })
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    await ouvrirEdition(
      r.brouillon.type,
      r.brouillon.donnees ?? {},
      r.brouillon.base ?? '',
      r.brouillon.id,
      r.brouillon.version,
      r.prix_a_verifier ?? [],
    )
  }

  // Lot 18-4 B : ouverture demandée depuis l'agenda, une seule fois
  // par demande — une réponse tardive n'écrase jamais une saisie.
  const demandeTraitee = useRef(0)
  useEffect(() => {
    if (!demandeExterne || demandeExterne.cle === demandeTraitee.current) return
    demandeTraitee.current = demandeExterne.cle
    changerOnglet(demandeExterne.type === 'tableur' ? 'tableur' : 'documents')
    if (demandeExterne.type === 'tableur') return
    void (async () => {
      // Un document en cours de saisie est d'abord gardé en brouillon.
      if (vue === 'edition') await enregistrerBrouillon()
      if (demandeExterne.brouillonId) {
        await ouvrirBrouillon(demandeExterne.brouillonId)
      } else if (demandeExterne.donnees) {
        await ouvrirEdition(
          demandeExterne.type, demandeExterne.donnees as Donnees, '', '', null)
      } else if (demandeExterne.document) {
        await ouvrirDocument(demandeExterne.document, false)
      } else {
        await nouveau(demandeExterne.type)
      }
    })()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [demandeExterne])

  const ouvrirDocument = async (doc: any, dupliquer: boolean) => {
    const r = await app.DocumentsOutil('document-ouvrir', {
      chemin_json: doc.chemin_json,
    })
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    // Modifier : nouvelle version (base). Dupliquer : copie sans numéro.
    const d: Donnees = { ...(r.donnees ?? {}) }
    if (dupliquer && estContrat(r.type)) {
      d.etat_contrat = 'brouillon'
      delete d.avenant_de
    }
    await ouvrirEdition(
      r.type,
      d,
      dupliquer ? '' : r.base,
      '',
      null,
      r.prix_a_verifier ?? [],
    )
    if (!dupliquer) setNumeroOuverture(String(r.numero ?? ''))
  }

  const imprimerVierge = async (type: string) => {
    setOccupe(true)
    const r = await app.DocumentsOutil('vierge', { type })
    setOccupe(false)
    if (r.erreur) setMessage(r.erreur)
    else {
      const pdf = fichierDe(r.fichiers?.pdf ?? r.fichier)
      if (pdf) surLireDocument(pdf)
      else setMessage(r.note ?? 'Modèle vierge créé.')
    }
  }

  const manquants = useMemo(
    () => (schema ? champsManquants(schema, donnees) : []),
    [schema, donnees],
  )
  const totaux = useMemo(
    () =>
      typeDoc === 'devis'
        ? totauxDevis(donnees)
        : typeDoc === 'devis_contrat'
          ? totauxDevis(donnees, true)
          : null,
    [typeDoc, donnees],
  )
  // Lot 18-5 A : contrat validé ou signé ouvert depuis un document
  // existant : lecture seule, la modification passe par un avenant.
  const contratVerrouille =
    estContrat(typeDoc) && etatOuverture !== 'brouillon'
  const etatContrat = estContrat(typeDoc)
    ? lireEtatContrat(donnees)
    : 'brouillon'
  const releve = typeDoc === 'releve' ? releveCompteur(donnees) : null
  // Lot 18-5 B : un relevé qui porte la référence du contrat reprend
  // l'ancien relevé, le forfait, l'appareil et le client. Seulement
  // les champs vides : une saisie en cours n'est jamais écrasée, et
  // une réponse tardive (référence déjà changée) est ignorée.
  const releveReference = useRef('')
  useEffect(() => {
    if (typeDoc !== 'releve' || vue !== 'edition') return
    const reference = String(donnees.contrat ?? '').trim()
    const session = edition.current
    const cle = `${session}|${reference}`
    if (!reference || cle === releveReference.current) return
    // Attendre la fin de la frappe : une seule recherche.
    const minuteur = window.setTimeout(() => {
    releveReference.current = cle
    void app.DocumentsOutil('contrats-releve-info', {
      contrat: reference,
    }).then((rep) => {
      if (session !== edition.current || !rep.trouve) return
      if (String(donneesRef.current.contrat ?? '').trim() !== reference) return
      const repris = rep.donnees ?? {}
      setDonnees((d) => {
        const suivant = { ...d }
        if (!suivant.client?.nom && repris.client) suivant.client = repris.client
        if (!suivant.site && repris.site) suivant.site = repris.site
        if (!suivant.equipement?.nom && repris.equipement)
          suivant.equipement = repris.equipement
        if ((suivant.forfait_copies_mois === undefined
            || suivant.forfait_copies_mois === '')
          && repris.forfait_copies_mois !== undefined)
          suivant.forfait_copies_mois = repris.forfait_copies_mois
        const compteursVides = !Array.isArray(suivant.compteurs)
          || suivant.compteurs.every(
            (c: any) => (c?.ancien === undefined || c?.ancien === '')
              && (c?.nouveau === undefined || c?.nouveau === ''))
        if (compteursVides && Array.isArray(repris.compteurs))
          suivant.compteurs = repris.compteurs
        return suivant
      })
    })
    }, 600)
    return () => window.clearTimeout(minuteur)
  }, [typeDoc, vue, donnees.contrat])

  const generer = async (signer = false) => {
    if (!schema || manquants.length > 0 || (contratVerrouille && !signer)) return
    const choisis = [
      ...(formats.word ? ['word'] : []),
      ...(formats.pdf ? ['pdf'] : []),
      ...(formats.excel && excelDisponible(typeDoc) ? ['excel'] : []),
    ]
    if (choisis.length === 0) {
      setMessage('Choisis au moins un format (Word, PDF ou Excel).')
      return
    }
    setOccupe(true)
    window.clearTimeout(minuteurBrouillon.current)
    await enregistrerBrouillon()
    const contenu = signer
      ? { ...donneesRef.current, etat_contrat: 'signe' }
      : donneesRef.current
    const r = await app.DocumentsOutil('creer', {
      type: typeDoc,
      ...contenu,
      ...(base ? { _base: base } : {}),
      ...(casesSignature.signature ? { _signature: true } : {}),
      ...(casesSignature.cachet ? { _cachet: true } : {}),
      _formats: choisis,
    })
    setOccupe(false)
    signalerAgenda() // la « fiche à faire » disparaît tout de suite
    // Validation backend : bloquants montrés avec clic vers le champ,
    // saisie et brouillon gardés tels quels ; avertissements à part.
    const lus = lireProblemes(r)
    if (r.erreur || lus.bloquants.length > 0) {
      setProblemes(lus)
      setMessage(
        'Le document n’est pas validé : corrige les points ci-dessous, ' +
          'ton brouillon est gardé.',
      )
      return
    }
    setProblemes({ bloquants: [], avertissements: lus.avertissements })
    setResultat({
      ...r,
      avertissements: lus.avertissements.map((a) => a.message),
    })
    // Généré : les cases se décochent, le prochain document repart sans.
    setCasesSignature({ signature: false, cachet: false })
    setMessage('')
    if (estContrat(typeDoc)) {
      // Validé ou signé à l'instant : l'écran se verrouille tout de suite.
      setEtatOuverture(lireEtatContrat(r))
      setNumeroOuverture(String(r.numero ?? ''))
      if (signer) setDonnees(contenu)
    }
    if (r.suivi?.proposee) setPropositionSuivi(r.suivi.proposee)
    if (r.suivi?.ajoutee) setRechargerSuivi((n) => n + 1)
    // Le brouillon a donné un document : on le retire (avec accord
    // implicite de la génération, le document créé le remplace).
    const idBrouillon = editionRef.current.brouillonId
    if (idBrouillon) {
      await app.DocumentsOutil('brouillon-supprimer', {
        id: idBrouillon,
        confirme: true,
      })
    }
    editionRef.current = {
      ...editionRef.current,
      base: r.chemin_json || editionRef.current.base,
      brouillonId: '',
      versionBrouillon: null,
    }
    setBrouillonId('')
    setVersionBrouillon(null)
    if (r.chemin_json) setBase(r.chemin_json)
  }

  // Lot 18-5 A : avenant d'un contrat validé/signé — copie en brouillon,
  // liée au contrat d'origine (avenant_de), jamais une modification du
  // contrat lui-même. Le backend garde le lien et le numéro d'origine.
  const creerAvenant = async () => {
    const copie: Donnees = JSON.parse(JSON.stringify(donneesRef.current))
    copie.etat_contrat = 'brouillon'
    // La base reste le contrat d'origine : le backend vérifie le lien et
    // donne un nouveau numéro.
    copie.avenant_de = numeroOuverture
    await ouvrirEdition(typeDoc, copie, base, '', null, [], true)
    setMessage(
      'Avenant en brouillon, lié au contrat d’origine : le contrat ' +
        'validé ou signé ne change pas.',
    )
  }

  const chercherProduits = async (mots: string, cible: number | null) => {
    setCibleLigneProduit(cible)
    setOccupe(true)
    setRechercheProduits(true)
    setMessageProduits('')
    try {
      const r = await app.DocumentsOutil('produits-chercher', { mots })
      if (r.erreur) {
        // Juste sous le bouton Chercher, pas en haut du formulaire.
        setProduits(null)
        setMessageProduits(
          /aucun site/i.test(String(r.erreur))
            ? 'Aucun site configuré : ajoutez vos sites dans Paramètres > Documents > Nos sites.'
            : String(r.erreur),
        )
      } else setProduits(r)
    } finally {
      setOccupe(false)
      setRechercheProduits(false)
    }
  }

  const ajouterProduit = async (produit: any, prixType?: string) => {
    const r = await app.DocumentsOutil('produit-ligne', {
      produit,
      quantite: quantiteProduit,
      tva_pct: donnees.tva_pct ?? 18,
      ...(prixType ? { prix_type: prixType } : {}),
    })
    if (r.erreur) {
      if (String(r.erreur).includes('HT ou TTC')) {
        setDemandeHtTtc(produit)
      } else setMessageProduits(r.erreur)
      return
    }
    setDemandeHtTtc(null)
    setProduits(null)
    setDonnees((d) => {
      const lignes = Array.isArray(d.lignes) ? [...d.lignes] : []
      if (cibleLigneProduit !== null && lignes[cibleLigneProduit]) {
        lignes[cibleLigneProduit] = {
          ...lignes[cibleLigneProduit],
          prix_unitaire: r.ligne.prix_unitaire,
          source_prix: r.ligne.source_prix,
        }
      } else {
        const vide = lignes.findIndex(
          (l) => !String(l?.designation ?? '').trim(),
        )
        if (vide >= 0) lignes[vide] = r.ligne
        else lignes.push(r.ligne)
      }
      return { ...d, lignes }
    })
    setPrixAVerifier([])
  }

  // Lot 18-9 : ligne venue de l'écran Prix. Elle ne contient que
  // désignation, détail, quantité et prix de vente HT (secret :
  // jamais l'achat, le transport, la douane ni la marge).
  const ajouterLignePrixAuDevis = async (ligne: LigneDevisPrix) => {
    if (typeDoc === 'devis' && vue === 'edition') {
      setDonnees((d) => {
        const lignes = Array.isArray(d.lignes) ? [...d.lignes] : []
        const vide = lignes.findIndex(
          (l) => !String(l?.designation ?? '').trim(),
        )
        if (vide >= 0) lignes[vide] = ligne
        else lignes.push(ligne)
        return { ...d, lignes }
      })
      changerOnglet('documents')
      setVue('edition')
      setMessage('Ligne ajoutée au devis : vérifie le client et les prix.')
      return
    }
    // Pas de devis ouvert : un document en cours est d'abord gardé
    // en brouillon, puis nouveau devis avec la ligne (comme
    // nouveau('devis'), données construites avant l'ouverture).
    if (vue === 'edition') await enregistrerBrouillon()
    changerOnglet('documents')
    setOccupe(true)
    const r = await app.DocumentsOutil('formulaire', { type: 'devis' })
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    const aujourdhui = new Date().toISOString().slice(0, 10)
    const d = donneesNouvelles('devis', r as SchemaFormulaire, aujourdhui)
    const lignes = Array.isArray(d.lignes) ? [...d.lignes] : []
    const vide = lignes.findIndex(
      (l) => !String(l?.designation ?? '').trim(),
    )
    if (vide >= 0) lignes[vide] = ligne
    else lignes.push(ligne)
    d.lignes = lignes
    await ouvrirEdition('devis', d, '', '', null)
    setMessage('Nouveau devis avec la ligne : vérifie le client et les prix.')
  }

  const demanderSam = (cle: string, libelle: string) => {
    const valeur = String(lireChemin(donnees, cle) ?? '')
    const contexte = [
      donnees.client?.nom ? `client ${donnees.client.nom}` : '',
      donnees.objet ? `objet : ${donnees.objet}` : '',
      donnees.probleme && cle !== 'probleme'
        ? `problème : ${donnees.probleme}`
        : '',
    ]
      .filter(Boolean)
      .join(' ; ')
    setCibleSam({ cle, libelle })
    surDemanderSam(
      demandeSamPourChamp(schema?.nom ?? typeDoc, libelle, valeur, contexte),
    )
    setMessage('Demande envoyée à SAM : sa proposition arrivera ici, à accepter ou refuser.')
  }

  const allerAuChamp = (cle: string) => {
    // Un problème de tableau (« visites ») mène à sa première case.
    const champ =
      document.querySelector<HTMLElement>(`[data-champ="${cle}"]`) ??
      document.querySelector<HTMLElement>(`[data-champ^="${cle}."]`)
    champ?.focus()
    champ?.scrollIntoView?.({ block: 'center' })
  }

  const champFormulaire = (champ: SchemaFormulaire['champs'][number]) => {
    const valeur = lireChemin(donnees, champ.cle)
    const changer = (v: any) => {
      let d = ecrireChemin(donnees, champ.cle, v)
      // Client connu : contact, téléphone et adresse proposés.
      if (champ.cle === 'client.nom') {
        const connu = clients.find(
          (c) => c.nom.toLocaleLowerCase('fr') === String(v).toLocaleLowerCase('fr'),
        )
        if (connu) {
          if (!d.client?.contact && connu.contact)
            d = ecrireChemin(d, 'client.contact', connu.contact)
          if (!d.client?.telephone && connu.telephone)
            d = ecrireChemin(d, 'client.telephone', connu.telephone)
          if (!d.client?.adresse && connu.adresse)
            d = ecrireChemin(d, 'client.adresse', connu.adresse)
        }
      }
      setDonnees(d)
    }
    const manquant = manquants.some((m) => m.cle === champ.cle)
    return (
      <div key={champ.cle} className="documents-champ">
        <span className="documents-champ-tete">
          <label htmlFor={`champ-${champ.cle}`}>
            {champ.libelle}
            {champ.obligatoire ? ' *' : ''}
          </label>
          {(champ.genre === 'texte_long' || champ.genre === 'texte') && (
            <button
              type="button"
              className="documents-sam"
              onClick={() => demanderSam(champ.cle, champ.libelle)}
            >
              Demander à SAM
            </button>
          )}
        </span>
        {champ.genre === 'choix' && champ.multiple ? (
          <span
            className="documents-choix-multiple"
            role="group"
            aria-label={champ.libelle}
          >
            {optionsChamp(champ.options).map((o, i) => {
              const choisis = Array.isArray(valeur)
                ? valeur.map(String)
                : String(valeur ?? '').split(/[,;]/).map((v) => v.trim()).filter(Boolean)
              return (
                <label key={o.valeur}>
                  <input
                    id={i === 0 ? `champ-${champ.cle}` : undefined}
                    data-champ={i === 0 ? champ.cle : undefined}
                    type="checkbox"
                    checked={choisis.includes(o.valeur)}
                    onChange={(e) =>
                      changer(
                        e.target.checked
                          ? [...choisis, o.valeur]
                          : choisis.filter((v) => v !== o.valeur),
                      )
                    }
                  />{' '}
                  {o.libelle}
                </label>
              )
            })}
          </span>
        ) : champ.genre === 'choix' ? (
          <select
            id={`champ-${champ.cle}`}
            data-champ={champ.cle}
            className={manquant ? 'manquant' : ''}
            value={String(valeur ?? '')}
            onChange={(e) => changer(e.target.value)}
          >
            <option value="">— Choisir —</option>
            {optionsChamp(champ.options).map((o) => (
              <option key={o.valeur} value={o.valeur}>
                {o.libelle}
              </option>
            ))}
          </select>
        ) : champ.genre === 'case' ? (
          <input
            id={`champ-${champ.cle}`}
            data-champ={champ.cle}
            type="checkbox"
            checked={Boolean(valeur)}
            onChange={(e) => changer(e.target.checked)}
          />
        ) : champ.genre === 'texte_long' ? (
          <textarea
            id={`champ-${champ.cle}`}
            data-champ={champ.cle}
            className={manquant ? 'manquant' : ''}
            rows={3}
            value={String(valeur ?? '')}
            onChange={(e) => changer(e.target.value)}
          />
        ) : champ.genre === 'liste' ? (
          <textarea
            id={`champ-${champ.cle}`}
            data-champ={champ.cle}
            className={manquant ? 'manquant' : ''}
            rows={3}
            placeholder="Un élément par ligne"
            value={Array.isArray(valeur) ? valeur.join('\n') : String(valeur ?? '')}
            onChange={(e) => changer(e.target.value.split('\n'))}
            onBlur={(e) => {
              // Lignes vides retirées en quittant, pas pendant la frappe :
              // sinon Entrée ne crée jamais la ligne suivante.
              const lignes = e.target.value.split('\n')
              if (lignes.some((l) => !l.trim())) changer(lignes.filter((l) => l.trim()))
            }}
          />
        ) : (
          <input
            id={`champ-${champ.cle}`}
            data-champ={champ.cle}
            className={manquant ? 'manquant' : ''}
            type={
              champ.genre === 'date'
                ? 'date'
                : champ.genre === 'heure'
                  ? 'time'
                  : champ.genre === 'nombre'
                    ? 'number'
                    : 'text'
            }
            list={champ.cle === 'client.nom' ? 'documents-clients' : undefined}
            value={String(valeur ?? '')}
            onChange={(e) =>
              changer(
                champ.genre === 'nombre'
                  ? e.target.value === ''
                    ? ''
                    : Number(e.target.value)
                  : e.target.value,
              )
            }
          />
        )}
      </div>
    )
  }

  const tableauFormulaire = (tableau: SchemaFormulaire['tableaux'][number]) => {
    const lignes: any[] = Array.isArray(donnees[tableau.cle])
      ? donnees[tableau.cle]
      : []
    const changerLignes = (nouvelles: any[]) =>
      setDonnees((d) => ({ ...d, [tableau.cle]: nouvelles }))
    return (
      <fieldset key={tableau.cle} className="documents-tableau">
        <legend>
          {tableau.libelle}
          {tableau.obligatoire ? ' *' : ''}
        </legend>
        <div className="documents-tableau-zone">
          <table>
            <thead>
              <tr>
                {tableau.colonnes.map((c) => (
                  <th key={c.cle}>{c.libelle}</th>
                ))}
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {lignes.map((ligne, i) => (
                <tr key={i}>
                  {tableau.colonnes.map((colonne) => (
                    <td key={colonne.cle}>
                      {colonne.genre === 'calcule' ? (
                        <span className="documents-total-ligne">
                          {releve
                            ? releve.lignes[i] === null || releve.lignes[i] === undefined
                              ? '—'
                              : formaterMontant(releve.lignes[i] as number)
                            : totaux?.lignes[i] !== null &&
                          totaux?.lignes[i] !== undefined
                            ? formaterMontant(totaux.lignes[i] as number)
                            : '—'}
                        </span>
                      ) : colonne.genre === 'choix' ? (
                        <select
                          data-champ={`${tableau.cle}.${i}.${colonne.cle}`}
                          aria-label={`${colonne.libelle} ligne ${i + 1}`}
                          value={String(ligne?.[colonne.cle] ?? '')}
                          onChange={(e) => {
                            const copie = [...lignes]
                            copie[i] = { ...copie[i], [colonne.cle]: e.target.value }
                            changerLignes(copie)
                          }}
                        >
                          <option value="">—</option>
                          {optionsChamp(colonne.options).map((o) => (
                            <option key={o.valeur} value={o.valeur}>
                              {o.libelle}
                            </option>
                          ))}
                        </select>
                      ) : colonne.genre === 'case' ? (
                        <input
                          type="checkbox"
                          aria-label={`${colonne.libelle} ligne ${i + 1}`}
                          checked={Boolean(ligne?.[colonne.cle])}
                          onChange={(e) => {
                            const copie = [...lignes]
                            copie[i] = { ...copie[i], [colonne.cle]: e.target.checked }
                            changerLignes(copie)
                          }}
                        />
                      ) : (
                        <input
                          data-champ={`${tableau.cle}.${i}.${colonne.cle}`}
                          aria-label={`${colonne.libelle} ligne ${i + 1}`}
                          type={
                            colonne.genre === 'nombre'
                              ? 'number'
                              : colonne.genre === 'date'
                                ? 'date'
                                : 'text'
                          }
                          value={String(ligne?.[colonne.cle] ?? '')}
                          onChange={(e) => {
                            const copie = [...lignes]
                            copie[i] = {
                              ...copie[i],
                              [colonne.cle]:
                                colonne.genre === 'nombre'
                                  ? e.target.value === ''
                                    ? ''
                                    : Number(e.target.value)
                                  : e.target.value,
                            }
                            changerLignes(copie)
                          }}
                        />
                      )}
                    </td>
                  ))}
                  <td className="documents-ligne-actions">
                    <button
                      type="button"
                      aria-label={`Monter la ligne ${i + 1}`}
                      onClick={() =>
                        changerLignes(
                          appliquerOperationLigne(lignes, { genre: 'deplacer', index: i, sens: -1 }, () => ligneVideTableau(tableau)),
                        )
                      }
                    >
                      ↑
                    </button>
                    <button
                      type="button"
                      aria-label={`Descendre la ligne ${i + 1}`}
                      onClick={() =>
                        changerLignes(
                          appliquerOperationLigne(lignes, { genre: 'deplacer', index: i, sens: 1 }, () => ligneVideTableau(tableau)),
                        )
                      }
                    >
                      ↓
                    </button>
                    <button
                      type="button"
                      aria-label={`Copier la ligne ${i + 1}`}
                      onClick={() =>
                        changerLignes(
                          appliquerOperationLigne(lignes, { genre: 'copier', index: i }, () => ligneVideTableau(tableau)),
                        )
                      }
                      title="Copier la ligne"
                    >
                      ⧉
                    </button>
                    <button
                      type="button"
                      aria-label={`Retirer la ligne ${i + 1}`}
                      onClick={() =>
                        changerLignes(
                          appliquerOperationLigne(lignes, { genre: 'retirer', index: i }, () => ligneVideTableau(tableau)),
                        )
                      }
                      title="Retirer la ligne"
                    >
                      ✕
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <button
          type="button"
          className="documents-bouton"
          onClick={() =>
            changerLignes(
              appliquerOperationLigne(lignes, { genre: 'ajouter' }, () => ligneVideTableau(tableau)),
            )
          }
        >
          Ajouter une ligne
        </button>
        {tableau.cle === 'lignes' && totaux && (
          <p className="documents-totaux" role="status">
            Total HT : <strong>{formaterMontant(totaux.totalHt)} F CFA</strong> ·
            TVA {totaux.tvaPct} % : {formaterMontant(totaux.montantTva)} F CFA ·
            Total TTC : <strong>{formaterMontant(totaux.totalTtc)} F CFA</strong>
          </p>
        )}
      </fieldset>
    )
  }

  // Lot 18-6 : formulaire de la fiche technique — listes imbriquées
  // (produits, options, accessoires, sections) : ajouter, retirer,
  // déplacer ; photo par le sélecteur de fichiers Windows existant.
  const champFiche = (
    libelle: string,
    valeur: any,
    changer: (v: string) => void,
    long = false,
  ) => (
    <div className="documents-champ">
      <label>{libelle}</label>
      {long ? (
        <textarea
          rows={3}
          value={String(valeur ?? '')}
          onChange={(e) => changer(e.target.value)}
        />
      ) : (
        <input
          type="text"
          value={String(valeur ?? '')}
          onChange={(e) => changer(e.target.value)}
        />
      )}
    </div>
  )

  const boutonsListeFiche = (
    nom: string,
    index: number,
    lignes: any[],
    changer: (nouvelles: any[]) => void,
    vide: () => any,
  ) => (
    <span className="documents-fiche-actions">
      <button
        type="button"
        className="documents-bouton"
        aria-label={`Monter ${nom} ${index + 1}`}
        onClick={() =>
          changer(appliquerOperationLigne(lignes, { genre: 'deplacer', index, sens: -1 }, vide))
        }
      >
        ↑
      </button>
      <button
        type="button"
        className="documents-bouton"
        aria-label={`Descendre ${nom} ${index + 1}`}
        onClick={() =>
          changer(appliquerOperationLigne(lignes, { genre: 'deplacer', index, sens: 1 }, vide))
        }
      >
        ↓
      </button>
      <button
        type="button"
        className="documents-bouton"
        aria-label={`Retirer ${nom} ${index + 1}`}
        onClick={() =>
          changer(appliquerOperationLigne(lignes, { genre: 'retirer', index }, vide))
        }
      >
        Retirer
      </button>
    </span>
  )

  const choisirPhotoFiche = async (): Promise<string> => {
    const fichiers = await app.ChoisirFichiers()
    const fichier = fichiers.find((f) => f.chemin)
    if (!fichier && fichiers[0]?.erreur) setMessage(fichiers[0].erreur)
    return fichier?.chemin ?? ''
  }

  const produitFiche = (
    produit: any,
    changerProduit: (p: any) => void,
    titre: string,
  ) => {
    const caracteristiques: any[] = Array.isArray(produit.caracteristiques)
      ? produit.caracteristiques
      : []
    const photos: any[] = Array.isArray(produit.photos) ? produit.photos : []
    const changer = (cle: string, valeur: any) =>
      changerProduit({ ...produit, [cle]: valeur })
    return (
      <fieldset className="documents-tableau documents-fiche-bloc">
        <legend>{titre}</legend>
        {champFiche('Nom', produit.nom, (v) => changer('nom', v))}
        {champFiche('Référence', produit.reference, (v) => changer('reference', v))}
        {champFiche('Marque', produit.marque, (v) => changer('marque', v))}
        {champFiche('Quantité (nombre ou texte)', produit.quantite, (v) =>
          changer('quantite', v),
        )}
        <div className="documents-champ">
          <label>Taille</label>
          <select
            value={String(produit.taille ?? '')}
            onChange={(e) => changer('taille', e.target.value)}
          >
            <option value="">Automatique</option>
            <option value="grande">Grande</option>
            <option value="ligne">Ligne</option>
          </select>
        </div>
        {champFiche('Description', produit.description, (v) => changer('description', v), true)}
        {champFiche("L'essentiel (produit en ligne)", produit.essentiel, (v) =>
          changer('essentiel', v),
        )}
        {champFiche('Remarque', produit.remarque, (v) => changer('remarque', v), true)}
        {champFiche('Source (constructeur)', produit.source, (v) => changer('source', v))}
        <p className="documents-note">Caractéristiques</p>
        {caracteristiques.map((c, i) => (
          <div key={i} className="documents-fiche-ligne">
            <input
              type="text"
              aria-label={`Libellé de la caractéristique ${i + 1}`}
              placeholder="Libellé"
              value={String(c.libelle ?? '')}
              onChange={(e) => {
                const copie = [...caracteristiques]
                copie[i] = { ...copie[i], libelle: e.target.value }
                changer('caracteristiques', copie)
              }}
            />
            <input
              type="text"
              aria-label={`Valeur de la caractéristique ${i + 1}`}
              placeholder="Valeur (vide = à confirmer)"
              value={String(c.valeur ?? '')}
              onChange={(e) => {
                const copie = [...caracteristiques]
                copie[i] = { ...copie[i], valeur: e.target.value }
                changer('caracteristiques', copie)
              }}
            />
            {boutonsListeFiche('la caractéristique', i, caracteristiques, (n) =>
              changer('caracteristiques', n), () => ({ libelle: '', valeur: '' }))}
          </div>
        ))}
        <button
          type="button"
          className="documents-bouton"
          onClick={() =>
            changer('caracteristiques', [...caracteristiques, { libelle: '', valeur: '' }])
          }
        >
          Ajouter une caractéristique
        </button>
        <p className="documents-note">Photos (JPEG ou PNG, 3 Mo au plus)</p>
        {photos.map((photo, i) => (
          <div key={i} className="documents-fiche-ligne">
            <span>{String(photo.fichier ?? '').split(/[\\/]/).pop()}</span>
            <input
              type="text"
              aria-label={`Légende de la photo ${i + 1}`}
              placeholder="Légende"
              value={String(photo.legende ?? '')}
              onChange={(e) => {
                const copie = [...photos]
                copie[i] = { ...copie[i], legende: e.target.value }
                changer('photos', copie)
              }}
            />
            <button
              type="button"
              className="documents-bouton"
              aria-label={`Retirer la photo ${i + 1}`}
              onClick={() => changer('photos', photos.filter((_, j) => j !== i))}
            >
              Retirer
            </button>
          </div>
        ))}
        <button
          type="button"
          className="documents-bouton"
          onClick={async () => {
            const chemin = await choisirPhotoFiche()
            if (chemin) changer('photos', [...photos, { fichier: chemin, legende: '' }])
          }}
        >
          Ajouter une photo
        </button>
      </fieldset>
    )
  }

  const ficheFormulaire = () => {
    const liste = (cle: string): any[] =>
      Array.isArray(donnees[cle]) ? donnees[cle] : []
    const changerListe = (cle: string, nouvelles: any[]) =>
      setDonnees((d) => ({ ...d, [cle]: nouvelles }))
    const produits = liste('produits')
    const options = liste('options')
    const comparaison = liste('comparaison')
    const accessoires = liste('accessoires')
    const sections = liste('sections')
    const produitVide = () => ({
      nom: '', reference: '', marque: '', quantite: 1, taille: '',
      photos: [], description: '', essentiel: '', caracteristiques: [],
      remarque: '', source: '',
    })
    const changerOptions = (nouvelles: any[]) =>
      setDonnees((d) => ({
        ...d,
        options: nouvelles,
        // Une valeur par option dans la comparaison.
        comparaison: (Array.isArray(d.comparaison) ? d.comparaison : []).map(
          (ligne: any) => ({
            ...ligne,
            valeurs: Array.from(
              { length: nouvelles.length },
              (_, i) => ligne.valeurs?.[i] ?? '',
            ),
          }),
        ),
      }))
    return (
      <>
        <fieldset className="documents-tableau">
          <legend>Produits</legend>
          {produits.map((produit, i) => (
            <div key={i}>
              {boutonsListeFiche('le produit', i, produits, (n) =>
                changerListe('produits', n), produitVide)}
              {produitFiche(produit, (p) => {
                const copie = [...produits]
                copie[i] = p
                changerListe('produits', copie)
              }, `Produit ${i + 1}`)}
            </div>
          ))}
          <button
            type="button"
            className="documents-bouton"
            data-champ="produits"
            onClick={() => changerListe('produits', [...produits, produitVide()])}
          >
            Ajouter un produit
          </button>
        </fieldset>
        <fieldset className="documents-tableau">
          <legend>Options</legend>
          {options.map((option, i) => {
            const produitsOption: any[] = Array.isArray(option.produits)
              ? option.produits
              : []
            const changerOption = (o: any) => {
              const copie = [...options]
              copie[i] = o
              changerOptions(copie)
            }
            return (
              <div key={i}>
                {boutonsListeFiche("l'option", i, options, changerOptions, () => ({
                  titre: '', texte: '', produits: [], remarque: '',
                }))}
                <fieldset className="documents-tableau documents-fiche-bloc">
                  <legend>{`Option ${String.fromCharCode(65 + i)}`}</legend>
                  {champFiche('Titre', option.titre, (v) =>
                    changerOption({ ...option, titre: v }))}
                  {champFiche('Texte', option.texte, (v) =>
                    changerOption({ ...option, texte: v }), true)}
                  {champFiche('Remarque', option.remarque, (v) =>
                    changerOption({ ...option, remarque: v }), true)}
                  {produitsOption.map((produit, j) => (
                    <div key={j}>
                      {boutonsListeFiche('le produit', j, produitsOption, (n) =>
                        changerOption({ ...option, produits: n }), produitVide)}
                      {produitFiche(produit, (p) => {
                        const copie = [...produitsOption]
                        copie[j] = p
                        changerOption({ ...option, produits: copie })
                      }, `Produit ${j + 1} de l'option`)}
                    </div>
                  ))}
                  <button
                    type="button"
                    className="documents-bouton"
                    onClick={() =>
                      changerOption({
                        ...option,
                        produits: [...produitsOption, produitVide()],
                      })}
                  >
                    Ajouter un produit
                  </button>
                </fieldset>
              </div>
            )
          })}
          <button
            type="button"
            className="documents-bouton"
            data-champ="options"
            onClick={() =>
              changerOptions([
                ...options,
                { titre: '', texte: '', produits: [], remarque: '' },
              ])}
          >
            Ajouter une option
          </button>
          <p className="documents-note">Les options en bref (une valeur par option)</p>
          {comparaison.map((ligne, i) => (
            <div key={i} className="documents-fiche-ligne">
              <input
                type="text"
                aria-label={`Critère ${i + 1}`}
                placeholder="Critère"
                value={String(ligne.critere ?? '')}
                onChange={(e) => {
                  const copie = [...comparaison]
                  copie[i] = { ...copie[i], critere: e.target.value }
                  changerListe('comparaison', copie)
                }}
              />
              {options.map((_, j) => (
                <input
                  key={j}
                  type="text"
                  aria-label={`Valeur option ${String.fromCharCode(65 + j)}, critère ${i + 1}`}
                  placeholder={`Option ${String.fromCharCode(65 + j)}`}
                  value={String(ligne.valeurs?.[j] ?? '')}
                  onChange={(e) => {
                    const copie = [...comparaison]
                    const valeurs = Array.from(
                      { length: options.length },
                      (_, k) => copie[i].valeurs?.[k] ?? '',
                    )
                    valeurs[j] = e.target.value
                    copie[i] = { ...copie[i], valeurs }
                    changerListe('comparaison', copie)
                  }}
                />
              ))}
              {boutonsListeFiche('le critère', i, comparaison, (n) =>
                changerListe('comparaison', n), () => ({
                  critere: '', valeurs: options.map(() => ''),
                }))}
            </div>
          ))}
          <button
            type="button"
            className="documents-bouton"
            data-champ="comparaison"
            onClick={() =>
              changerListe('comparaison', [
                ...comparaison,
                { critere: '', valeurs: options.map(() => '') },
              ])}
          >
            Ajouter un critère
          </button>
        </fieldset>
        <fieldset className="documents-tableau">
          <legend>Accessoires</legend>
          {accessoires.map((accessoire, i) => {
            const changerAccessoire = (a: any) => {
              const copie = [...accessoires]
              copie[i] = a
              changerListe('accessoires', copie)
            }
            return (
              <div key={i}>
                {boutonsListeFiche("l'accessoire", i, accessoires, (n) =>
                  changerListe('accessoires', n), () => ({
                    nom: '', quantite: '', usage: '', photo: { fichier: '' },
                  }))}
                <fieldset className="documents-tableau documents-fiche-bloc">
                  <legend>{`Accessoire ${i + 1}`}</legend>
                  {champFiche('Nom', accessoire.nom, (v) =>
                    changerAccessoire({ ...accessoire, nom: v }))}
                  {champFiche('Quantité (nombre ou texte)', accessoire.quantite, (v) =>
                    changerAccessoire({ ...accessoire, quantite: v }))}
                  {champFiche('Usage', accessoire.usage, (v) =>
                    changerAccessoire({ ...accessoire, usage: v }), true)}
                  {accessoire.photo?.fichier ? (
                    <p className="documents-note">
                      Photo : {String(accessoire.photo.fichier).split(/[\\/]/).pop()}{' '}
                      <button
                        type="button"
                        className="documents-bouton"
                        onClick={() =>
                          changerAccessoire({
                            ...accessoire, photo: { fichier: '' },
                          })}
                      >
                        Retirer la photo
                      </button>
                    </p>
                  ) : (
                    <button
                      type="button"
                      className="documents-bouton"
                      onClick={async () => {
                        const chemin = await choisirPhotoFiche()
                        if (chemin)
                          changerAccessoire({
                            ...accessoire, photo: { fichier: chemin },
                          })
                      }}
                    >
                      Ajouter une photo
                    </button>
                  )}
                </fieldset>
              </div>
            )
          })}
          <button
            type="button"
            className="documents-bouton"
            data-champ="accessoires"
            onClick={() =>
              changerListe('accessoires', [
                ...accessoires,
                { nom: '', quantite: '', usage: '', photo: { fichier: '' } },
              ])}
          >
            Ajouter un accessoire
          </button>
        </fieldset>
        <fieldset className="documents-tableau">
          <legend>Sections libres</legend>
          {sections.map((section, i) => {
            const changerSection = (s: any) => {
              const copie = [...sections]
              copie[i] = s
              changerListe('sections', copie)
            }
            return (
              <div key={i}>
                {boutonsListeFiche('la section', i, sections, (n) =>
                  changerListe('sections', n), () => ({
                    titre: '', texte: '', points: [],
                  }))}
                <fieldset className="documents-tableau documents-fiche-bloc">
                  <legend>{`Section ${i + 1}`}</legend>
                  {champFiche('Titre', section.titre, (v) =>
                    changerSection({ ...section, titre: v }))}
                  {champFiche('Texte', section.texte, (v) =>
                    changerSection({ ...section, texte: v }), true)}
                  <div className="documents-champ">
                    <label>Points (un par ligne)</label>
                    <textarea
                      rows={3}
                      value={
                        Array.isArray(section.points)
                          ? section.points.join('\n')
                          : String(section.points ?? '')
                      }
                      onChange={(e) =>
                        changerSection({
                          ...section, points: e.target.value.split('\n'),
                        })}
                      onBlur={(e) =>
                        changerSection({
                          ...section,
                          points: e.target.value
                            .split('\n')
                            .filter((ligne) => ligne.trim()),
                        })}
                    />
                  </div>
                </fieldset>
              </div>
            )
          })}
          <button
            type="button"
            className="documents-bouton"
            data-champ="sections"
            onClick={() =>
              changerListe('sections', [
                ...sections, { titre: '', texte: '', points: [] },
              ])}
          >
            Ajouter une section
          </button>
        </fieldset>
      </>
    )
  }

  // Dans la liste, icônes seules serrées à droite (format absent = pas
  // de trou, le dossier et les actions restent alignés) ; après Générer et
  // dans le chat, les mêmes boutons gardent leur texte.
  const boutonsFichier = (fichiers: any, iconesSeules = false) => {
    const dossier =
      fichierDe(fichiers?.pdf) ?? fichierDe(fichiers?.word) ?? fichierDe(fichiers?.excel)
    const entrees: Array<{
      nom: string
      present: boolean
      clic: () => void
      icone: React.ReactNode
    }> = [
      {
        nom: 'Lire',
        present: !!fichierDe(fichiers?.pdf),
        clic: () => surLireDocument(fichierDe(fichiers.pdf) as Fichier),
        icone: <IconeOeil taille={iconesSeules ? 18 : 14} />,
      },
      {
        nom: 'Word',
        present: !!fichierDe(fichiers?.word),
        clic: () => surOuvrirAvec(fichierDe(fichiers.word) as Fichier),
        icone: <IconeFichier extension=".docx" taille={iconesSeules ? 18 : 14} />,
      },
      {
        nom: 'PDF',
        present: !!fichierDe(fichiers?.pdf),
        clic: () => surOuvrirAvec(fichierDe(fichiers.pdf) as Fichier),
        icone: <IconeFichier extension=".pdf" taille={iconesSeules ? 18 : 14} />,
      },
      {
        nom: 'Excel',
        present: !!fichierDe(fichiers?.excel),
        clic: () => surOuvrirAvec(fichierDe(fichiers.excel) as Fichier),
        icone: <IconeFichier extension=".xlsx" taille={iconesSeules ? 18 : 14} />,
      },
      {
        nom: 'Ouvrir le dossier',
        present: !!dossier,
        clic: () => surAfficherDossier(dossier as Fichier),
        icone: <IconeFichier extension="dossier" taille={iconesSeules ? 18 : 14} />,
      },
    ]
    return (
      <>
        {entrees.map((entree) =>
          !entree.present ? null : iconesSeules ? (
            <BoutonIconeListe key={entree.nom} nom={entree.nom} onClick={entree.clic}>
              {entree.icone}
            </BoutonIconeListe>
          ) : (
            <button
              key={entree.nom}
              type="button"
              className="documents-bouton"
              onClick={entree.clic}
            >
              {entree.icone} {entree.nom}
            </button>
          ),
        )}
      </>
    )
  }

  // Lot 18-2 G : mêmes actions dans les trois affichages, corbeille
  // au bout de la ligne, même format que les autres icônes.
  const marqueSigne = (doc: any) =>
    (doc.signe?.signature || doc.signe?.cachet) && (
      <span
        className="documents-marque-signe"
        title={
          doc.signe.signature && doc.signe.cachet
            ? 'Document signé, avec cachet'
            : doc.signe.signature
              ? 'Document signé'
              : 'Document avec cachet'
        }
      >
        {doc.signe.signature && doc.signe.cachet
          ? 'Signé · cachet'
          : doc.signe.signature
            ? 'Signé'
            : 'Cachet'}
      </span>
    )
  // Lot 18-5 A : état du contrat dans la liste, si le backend le donne.
  const marqueEtatContrat = (doc: any) =>
    estContrat(String(doc.type ?? '')) &&
    (doc.etat_contrat ?? doc.etat) ? (
      <span className="documents-marque-signe">
        {LIBELLES_ETAT_CONTRAT[lireEtatContrat(doc)]}
      </span>
    ) : null
  const actionsDocument = (doc: any) => (
    <span className="documents-actions documents-actions-liste">
      {boutonsFichier(doc.fichiers, true)}
      <span className="documents-actions-separateur" aria-hidden="true" />
      <BoutonIconeListe nom="Modifier" onClick={() => void ouvrirDocument(doc, false)}>
        <IconeCrayon />
      </BoutonIconeListe>
      <BoutonIconeListe nom="Dupliquer" onClick={() => void ouvrirDocument(doc, true)}>
        <IconeDupliquer />
      </BoutonIconeListe>
      <BoutonIconeListe nom="Imprimer vierge" onClick={() => void imprimerVierge(doc.type)}>
        <IconeImprimerVierge />
      </BoutonIconeListe>
      <BoutonIconeListe
        nom={`Supprimer ${doc.titre}`}
        onClick={() =>
          setSuppression({
            genre: 'document',
            nom: doc.titre,
            doc,
            avertissement:
              'Attention : cette version (Word, PDF, Excel) ira dans la ' +
              'corbeille de Windows. Les autres versions resteront' +
              (doc.numero
                ? `, et le numéro ${doc.numero} ne sera jamais réutilisé.`
                : '.'),
          })
        }
      >
        <IconeCorbeille />
      </BoutonIconeListe>
    </span>
  )
  const titreBrouillon = (b: any) =>
    `${b.nom_type}${b.client ? ` — ${b.client}` : ''}${b.objet ? ` · ${b.objet}` : ''}`
  const actionsBrouillon = (b: any) => (
    <span className="documents-actions">
      <button type="button" className="documents-bouton" onClick={() => void ouvrirBrouillon(b.id)}>
        Reprendre
      </button>
      <BoutonCorbeille
        nom={titreBrouillon(b)}
        onClick={() =>
          setSuppression({
            genre: 'brouillon',
            nom: titreBrouillon(b),
            brouillon: b,
            avertissement:
              'Attention : ce brouillon sera supprimé pour de bon. ' +
              'Les documents déjà créés ne bougent pas.',
          })
        }
      />
    </span>
  )

  const prixProduit = (p: any) =>
    p.prix !== null && p.prix !== undefined ? (
      <>
        {formaterMontant(p.prix)} F CFA{' '}
        {p.prix_type === 'ht' ? 'HT' : p.prix_type === 'ttc' ? 'TTC' : '(HT ou TTC ?)'}
        {p.prix_barre ? <s> {formaterMontant(p.prix_barre)} F CFA</s> : null}
      </>
    ) : (
      <>prix non affiché</>
    )
  const actionsProduit = (p: any) => (
    <span className="documents-actions">
      <button
        type="button"
        className="documents-bouton"
        disabled={p.prix === null || p.prix === undefined}
        onClick={() => void ajouterProduit(p)}
      >
        {cibleLigneProduit !== null ? 'Mettre ce prix' : 'Ajouter au devis'}
      </button>
      <BoutonCorbeille
        nom={p.nom}
        onClick={() =>
          setSuppression({
            genre: 'produit',
            nom: p.nom,
            produit: p,
            avertissement:
              'Attention : ce produit sera seulement retiré de cette ' +
              'liste. Rien ne sera supprimé sur le site, ni dans le devis.',
          })
        }
      />
    </span>
  )


  // Un document en cours est caché derrière Signature ou Modèles aussi.
  const enEdition = vue === 'edition'
    || (vue === 'signature' && vueAvantSignature === 'edition')
    || (vue === 'modeles' && vueAvantModeles === 'edition')
  const entreeEdition: Entree = vueAvantEdition === 'brouillons' ? 'brouillons' : 'liste'
  const actif: Entree = onglet !== 'documents' ? onglet
    : vue === 'edition' ? entreeEdition : vue
  const aller = async (cible: Entree) => {
    if (cible === 'contrats' || cible === 'suivi' || cible === 'prix' || cible === 'tableur') {
      changerOnglet(cible)
      return
    }
    const formulaireVisible = onglet === 'documents' && vue === 'edition'
    changerOnglet('documents')
    if (cible === 'signature') ouvrirSignature()
    else if (cible === 'modeles') ouvrirModeles()
    // Retour d'une autre page : la saisie en cours est toujours là.
    else if (enEdition && !formulaireVisible && cible === entreeEdition) {
      if (vue === 'signature') fermerSignature()
      else setVue('edition')
    } else {
      if (enEdition) await enregistrerBrouillon()
      setMessage('')
      setVue(cible)
    }
  }
  const preparerRapport = async () => {
    setOccupe(true)
    const rep = await app.DocumentsOutil('rapport-preparer', {})
    setOccupe(false)
    if (rep.erreur) setMessage(rep.erreur)
    else {
      if (rep.message) setMessage(rep.message)
      if (!rep.existe && rep.brouillon?.id) await ouvrirBrouillon(rep.brouillon.id)
    }
  }
  const recents = [
    ...brouillons.map((b) => ({
      cle: `b-${b.id}`, type: b.type, date: String(b.modifie_le ?? ''), nom: titreBrouillon(b),
      detail: `Brouillon, ${formaterDateDocument(b.modifie_le)}`, icone: 'brouillons',
      ouvrir: () => void ouvrirBrouillon(b.id),
    })),
    ...(liste?.documents ?? []).map((d: any) => ({
      cle: d.chemin_json, type: d.type, date: String(d.date ?? ''), nom: d.titre,
      detail: [d.client, formaterDateDocument(d.date)].filter(Boolean).join(', '),
      icone: estContrat(d.type) ? 'contrats' : 'documents',
      ouvrir: () => void ouvrirDocument(d, false),
    })),
  ]
    .filter((r) => groupe === 'Tous' || groupeDe(r.type) === groupe)
    .sort((a, b) => b.date.localeCompare(a.date))
    .slice(0, 6)
  const nombreFiltres = [filtreType, filtreClient, filtreAnnee].filter(Boolean).length

  useEffetsMonPC(corps, visible && onglet !== 'tableur', occupe)
  useGlissement(menu, actif)
  useEntree(volet, `${onglet}|${vue}|${groupe}`, visible)

  return (
    <div className="documents-volet" ref={volet}>
      {suppression && (
        <QuestionSuppression
          nom={suppression.nom}
          avertissement={suppression.avertissement}
          surReponse={(oui) => {
            if (oui) void confirmerSuppression()
            else setSuppression(null)
          }}
        />
      )}
      <nav ref={menu} className="mp-theme doc-rail monpc-rail" role="tablist"
        aria-orientation="vertical" aria-label="Menu de Documents">
        {MENU.map(([id, nom, icone]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={id === actif}
            aria-current={id === actif ? 'page' : undefined}
            title={nom}
            onClick={() => void aller(id)}
          >
            <i>
              {id === actif && <span className="monpc-rail-rond" />}
              <Icone nom={icone} taille={23} gras={1.8} />
              {id === 'brouillons' && brouillons.length > 0 && (
                <b aria-hidden="true">{brouillons.length}</b>
              )}
            </i>
            {nom}
          </button>
        ))}
      </nav>

      <div ref={corps} className="mp-theme doc-corps" hidden={onglet === 'tableur'}>
      <Fond />
      {onglet === 'documents' && vue === 'signature' && (
        <div className="documents-liste">
          <button
            type="button"
            className="documents-bouton"
            onClick={fermerSignature}
          >
            {vueAvantSignature === 'edition' ? '← Retour au document' : '← Retour'}
          </button>
          <SignatureCachet />
        </div>
      )}

      {onglet === 'documents' && vue === 'modeles' && (
        <EditeurModeles
          surFermer={() => setVue(vueAvantModeles)}
          surLireDocument={surLireDocument}
        />
      )}

      {contratsMonte && (
        <div className="documents-onglet-contenu" hidden={onglet !== 'contrats'}>
          <Contrats
            visible={visible && onglet === 'contrats'}
            surOuvrir={(cheminJson) => {
              changerOnglet('documents')
              void ouvrirDocument({ chemin_json: cheminJson }, false)
            }}
            surAvenant={async (cheminJson) => {
              const r = await app.DocumentsOutil('document-ouvrir', {
                chemin_json: cheminJson,
              })
              if (r.erreur) {
                setMessage(r.erreur)
                return
              }
              changerOnglet('documents')
              const copie: Donnees = JSON.parse(
                JSON.stringify(r.donnees ?? {}))
              copie.etat_contrat = 'brouillon'
              copie.avenant_de = String(r.numero ?? '')
              await ouvrirEdition(r.type, copie, r.base, '', null, [], true)
              setNumeroOuverture(String(r.numero ?? ''))
              setMessage(
                'Avenant en brouillon, lié au contrat d’origine : ' +
                  'le contrat validé ou signé ne change pas.')
            }}
            surNouveau={(type, donnees) => {
              changerOnglet('documents')
              void ouvrirEdition(type, donnees as Donnees, '', '', null)
            }}
            surBrouillon={(brouillonId) => {
              changerOnglet('documents')
              void ouvrirBrouillon(brouillonId)
            }}
            surMettreAgenda={(visite) => surMettreAgenda?.(visite)}
          />
        </div>
      )}

      {suiviMonte && (
        <div className="documents-onglet-contenu" hidden={onglet !== 'suivi'}>
        <Suivi
          surLireDocument={surLireDocument}
          surOuvrirAvec={surOuvrirAvec}
          surAfficherDossier={surAfficherDossier}
          proposition={propositionSuivi}
          surPropositionTraitee={() => setPropositionSuivi(null)}
          recharger={rechargerSuivi}
        />
        </div>
      )}

      {prixMonte && (
        <div className="documents-onglet-contenu" hidden={onglet !== 'prix'}>
          <Prix
            surAjouterDevis={(ligne) => void ajouterLignePrixAuDevis(ligne)}
            brouillonDevisId={
              typeDoc === 'devis' && vue === 'edition' ? brouillonId : ''
            }
          />
        </div>
      )}

      {onglet === 'documents' && vue === 'nouveau' && (
        <div className="documents-liste">
          <div className="doc-tete">
            <h2>Nouveau document</h2>
            <div className="doc-groupes" role="group" aria-label="Groupe">
              {GROUPES.map((g) => (
                <button key={g} type="button" className="documents-bouton"
                  aria-pressed={g === groupe} onClick={() => setGroupe(g)}>
                  {g}
                </button>
              ))}
            </div>
          </div>
          {message && <p className="documents-note" role="status">{message}</p>}
          {recents.length > 0 && (
            <>
              <h3>Récents</h3>
              <ul className="doc-recents">
                {recents.map((r, i) => (
                  <li key={r.cle} className="doc-anime" style={rang(i)}>
                    <button type="button" disabled={occupe} onClick={r.ouvrir}>
                      <span className="doc-tuile"><Icone nom={r.icone} taille={18} /></span>
                      <span className="doc-recent-nom">{r.nom}<small>{r.detail}</small></span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          <h3>Créer un document</h3>
          <div key={groupe} className="doc-creer">
            {CARTES.filter(([, g]) => groupe === 'Tous' || g === groupe).map(([type, , detail], i) => (
              <div key={type} className="doc-anime" style={rang(i)}>
                <button type="button" className="doc-garde monpc-lueur monpc-penche" disabled={occupe}
                  onClick={() => void (type === 'rapport_semaine' ? preparerRapport() : nouveau(type))}>
                  <PageDeGarde type={type} />
                  <strong>{NOMS[type]}</strong>
                </button>
                {detail && <small>{detail}</small>}
              </div>
            ))}
          </div>
        </div>
      )}

      {onglet === 'documents' && vue === 'liste' && (
        <div className="documents-liste">
          <div className="doc-tete"><h2>Documents créés</h2></div>
          <div className="documents-filtres">
            <input
              type="search"
              aria-label="Rechercher un document"
              placeholder="Rechercher…"
              value={recherche}
              onChange={(e) => setRecherche(e.target.value)}
            />
            <button type="button" className="documents-bouton" aria-expanded={filtresOuverts}
              onClick={() => setFiltresOuverts((o) => !o)}>
              <Icone nom="filtre" taille={16} />
              Filtres{nombreFiltres > 0 ? ` (${nombreFiltres})` : ''}
            </button>
            <ChoixAffichage
              affichage={etatDocs.affichage}
              miniatures
              surChoix={etatDocs.setAffichage}
              etat={etatDocs}
              libelle="Affichage des documents créés"
            />
          </div>
          {filtresOuverts && (
          <div className="documents-filtres doc-filtres">
            <select aria-label="Filtrer par type" value={filtreType} onChange={(e) => setFiltreType(e.target.value)}>
              <option value="">Tous les types</option>
              {TYPES.map(([type, nom]) => (
                <option key={type} value={type}>
                  {nom}
                </option>
              ))}
            </select>
            <select aria-label="Filtrer par client" value={filtreClient} onChange={(e) => setFiltreClient(e.target.value)}>
              <option value="">Tous les clients</option>
              {(liste?.clients ?? []).map((c: string) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
            <select aria-label="Filtrer par année" value={filtreAnnee} onChange={(e) => setFiltreAnnee(e.target.value)}>
              <option value="">Toutes les années</option>
              {(liste?.annees ?? []).map((a: number) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
            <select aria-label="Trier les documents" value={triDocs} onChange={(e) => setTriDocs(e.target.value)}>
              <option value="recents">Plus récents d'abord</option>
              <option value="nom">Nom de A à Z</option>
              <option value="client">Client de A à Z</option>
              <option value="taille">Plus gros d'abord</option>
            </select>
          </div>
          )}
          {message && (
            <p className="documents-note" role="status">
              {message}
            </p>
          )}
          {lireProblemes(liste).avertissements.map((a) => (
            <p key={a.message} className="documents-alerte" role="alert">
              {a.message}
            </p>
          ))}
          {etatDocs.total === 0 ? (
            <p className="documents-note">Aucun document pour ces filtres.</p>
          ) : etatDocs.affichage === 'detail' ? (
            <div className="liste-detail-zone">
              <table className="liste-detail">
                <thead>
                  <tr>
                    <th>Nom</th>
                    <th>Type</th>
                    <th>Client</th>
                    <th>Date</th>
                    <th>Taille</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {etatDocs.affiches.map((doc: any) => (
                    <tr key={doc.chemin_json}>
                      <td>
                        {doc.titre}
                        {doc.version_doc > 1 ? ` · version ${doc.version_doc}` : ''}{' '}
                        {marqueSigne(doc)} {marqueEtatContrat(doc)}
                      </td>
                      <td>{doc.nom_type}</td>
                      <td>{doc.client || '—'}</td>
                      <td>{formaterDateDocument(doc.date)}</td>
                      <td>{formaterTaille(doc.taille)}</td>
                      <td className="liste-detail-actions">{actionsDocument(doc)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : etatDocs.affichage === 'miniatures' ? (
            <ul className="liste-miniatures">
              {etatDocs.affiches.map((doc: any) => (
                <li key={doc.chemin_json} className="liste-miniature">
                  <MiniatureDocument doc={doc} />
                  <span className="liste-miniature-titre">
                    {doc.titre}
                    <small>
                      {' '}
                      {formaterDateDocument(doc.date)}
                      {doc.version_doc > 1 ? ` · version ${doc.version_doc}` : ''}
                    </small>{' '}
                    {marqueSigne(doc)} {marqueEtatContrat(doc)}
                  </span>
                  <span className="liste-miniature-actions">{actionsDocument(doc)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <ul className="documents-cartes">
              {etatDocs.affiches.map((doc: any) => (
                <li key={doc.chemin_json} className="documents-carte monpc-lueur doc-anime">
                  <IconeFichier
                    extension={doc.chemin_pdf ? '.pdf' : doc.chemin_word ? '.docx' : '.xlsx'}
                    taille={22}
                  />
                  <span className="documents-carte-titre">
                    {doc.titre}
                    <small>
                      {' '}
                      {formaterDateDocument(doc.date)}
                      {doc.version_doc > 1 ? ` · version ${doc.version_doc}` : ''}
                    </small>{' '}
                    {marqueSigne(doc)} {marqueEtatContrat(doc)}
                  </span>
                  {actionsDocument(doc)}
                </li>
              ))}
            </ul>
          )}
          <BarrePages etat={etatDocs} libelle="Pages des documents créés" />
        </div>
      )}

      {onglet === 'documents' && vue === 'brouillons' && (
        <div className="documents-liste">
          <div className="doc-tete"><h2>Brouillons</h2></div>
          {message && <p className="documents-note" role="status">{message}</p>}
          <div className="documents-filtres">
            <input
              type="search"
              aria-label="Rechercher un brouillon"
              placeholder="Rechercher…"
              value={rechercheBrouillons}
              onChange={(e) => setRechercheBrouillons(e.target.value)}
            />
            <ChoixAffichage
              affichage={etatBrouillons.affichage}
              surChoix={etatBrouillons.setAffichage}
              etat={etatBrouillons}
              libelle="Affichage des brouillons"
            />
          </div>
          {etatBrouillons.affichage === 'detail' ? (
            <div className="liste-detail-zone">
              <table className="liste-detail">
                <thead>
                  <tr>
                    <th>Nom</th>
                    <th>Type</th>
                    <th>Client</th>
                    <th>Modifié le</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {etatBrouillons.affiches.map((b) => (
                    <tr key={b.id}>
                      <td>{titreBrouillon(b)}</td>
                      <td>{b.nom_type}</td>
                      <td>{b.client || '—'}</td>
                      <td>{formaterDateDocument(b.modifie_le)}</td>
                      <td className="liste-detail-actions">{actionsBrouillon(b)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <ul className="documents-cartes">
              {etatBrouillons.affiches.map((b) => (
                <li key={b.id} className="documents-carte monpc-lueur doc-anime">
                  <IconeFichier extension=".docx" taille={22} />
                  <span className="documents-carte-titre">
                    {titreBrouillon(b)}
                    <small> modifié le {formaterDateDocument(b.modifie_le)}</small>
                  </span>
                  {actionsBrouillon(b)}
                </li>
              ))}
              {etatBrouillons.total === 0 && (
                <li className="documents-note">
                  {brouillons.length > 0
                    ? 'Aucun brouillon pour cette recherche.'
                    : 'Aucun brouillon. Un document commencé se garde ici tout seul.'}
                </li>
              )}
            </ul>
          )}
          <BarrePages etat={etatBrouillons} libelle="Pages des brouillons" />
        </div>
      )}

      {onglet === 'documents' && vue === 'edition' && schema && (
        <div className="documents-edition">
          <div className="documents-formulaire">
            <div className="documents-barre">
              <button
                type="button"
                className="documents-bouton"
                onClick={async () => {
                  await enregistrerBrouillon()
                  setVue(vueAvantEdition)
                }}
              >
                ← Retour
              </button>
              <strong>{schema.nom}</strong>
              {base && <span className="documents-note">nouvelle version</span>}
              <span className="documents-note">Brouillon gardé tout seul</span>
            </div>
            {message && (
              <p className="documents-note" role="status">
                {message}
              </p>
            )}
            {typeDoc === 'rapport'
              && Array.isArray(donnees.lignes)
              && donnees.lignes.some((l: any) => l?.source) && (
              <div className="documents-proposition" role="note"
                aria-label="Sources des lignes du rapport">
                <p><strong>Sources des lignes</strong> (à l'écran seulement,
                  pas sur le document imprimé) :</p>
                <ul>
                  {donnees.lignes.filter((l: any) => l?.source).map(
                    (l: any, i: number) => (
                      <li key={i}>
                        {l.jour} — {l.travail} : {l.source}
                      </li>
                    ))}
                </ul>
              </div>
            )}
            {conflit && (
              <div className="documents-proposition" role="alertdialog" aria-label="Brouillon modifié ailleurs">
                <p>
                  Ce brouillon a été modifié dans une autre fenêtre. Recharger
                  sa version, ou garder la tienne (l'autre sera remplacée) ?
                </p>
                <button
                  type="button"
                  className="documents-bouton"
                  onClick={() => {
                    donneesEnregistrees.current = conflit.donnees ?? {}
                    setDonnees(donneesEnregistrees.current as Donnees)
                    setVersionBrouillon(conflit.version)
                    setConflit(null)
                  }}
                >
                  Recharger l'autre version
                </button>
                <button
                  type="button"
                  className="documents-bouton"
                  onClick={() => void enregistrerBrouillon(true)}
                >
                  Garder ma version
                </button>
              </div>
            )}
            {prixAVerifier.length > 0 && (
              <div className="documents-proposition" role="alert">
                <p>
                  Prix de plus de 7 jours :{' '}
                  {prixAVerifier
                    .map((p) => `${p.designation} (lu le ${p.date})`)
                    .join(', ')}
                  . Vérifier les prix sur nos sites ?
                </p>
                {prixAVerifier.map((p) => (
                  <button
                    key={p.ligne}
                    type="button"
                    className="documents-bouton"
                    onClick={() => void chercherProduits(p.designation, p.ligne)}
                  >
                    Vérifier « {p.designation} »
                  </button>
                ))}
                <button type="button" className="documents-bouton" onClick={() => setPrixAVerifier([])}>
                  Garder ces prix
                </button>
              </div>
            )}
            {propositionSam && cibleSam && !demandeTableur && (
              <div className="documents-proposition" role="alertdialog" aria-label="Texte proposé par SAM">
                <p>
                  <strong>SAM propose pour « {cibleSam.libelle} » :</strong>
                </p>
                <blockquote>{propositionSam}</blockquote>
                <button
                  type="button"
                  className="documents-bouton principal"
                  onClick={() => {
                    setDonnees((d) => ecrireChemin(d, cibleSam.cle, propositionSam))
                    setCibleSam(null)
                    surPropositionSamTraitee()
                  }}
                >
                  Accepter
                </button>
                <button
                  type="button"
                  className="documents-bouton"
                  onClick={() => {
                    setCibleSam(null)
                    surPropositionSamTraitee()
                  }}
                >
                  Refuser (garder ma saisie)
                </button>
              </div>
            )}
            {manquants.length > 0 && (
              <p className="documents-alerte" role="alert">
                Il manque :{' '}
                {manquants.map((m, i) => (
                  <span key={m.cle}>
                    {i > 0 ? ', ' : ''}
                    <button type="button" className="documents-lien" onClick={() => allerAuChamp(m.cle)}>
                      {m.libelle}
                    </button>
                  </span>
                ))}
              </p>
            )}
            {problemes.bloquants.length > 0 && (
              <div className="documents-proposition" role="alert">
                <p>
                  <strong>À corriger avant de valider :</strong>
                </p>
                <ul>
                  {problemes.bloquants.map((pr, i) => (
                    <li key={`${pr.champ ?? ''}-${i}`}>
                      {pr.champ ? (
                        <button
                          type="button"
                          className="documents-lien"
                          onClick={() => allerAuChamp(pr.champ as string)}
                        >
                          {pr.message}
                        </button>
                      ) : (
                        pr.message
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {problemes.avertissements.length > 0 && (
              <div className="documents-proposition" role="note">
                <p>
                  <strong>Avertissements</strong> (ils ne bloquent rien) :
                </p>
                <ul>
                  {problemes.avertissements.map((pr, i) => (
                    <li key={`${pr.champ ?? ''}-${i}`}>
                      {pr.champ ? (
                        <button
                          type="button"
                          className="documents-lien"
                          onClick={() => allerAuChamp(pr.champ as string)}
                        >
                          {pr.message}
                        </button>
                      ) : (
                        pr.message
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {estContrat(typeDoc) && (
              <div className="documents-proposition" role="note">
                <p>
                  <strong>État du contrat : </strong>
                  {contratVerrouille ? (
                    <>
                      {LIBELLES_ETAT_CONTRAT[etatOuverture]} — il ne change
                      plus. Pour modifier, crée un avenant lié à ce contrat.
                    </>
                  ) : (
                    <label>
                      <select
                        aria-label="État du contrat"
                        data-champ="etat_contrat"
                        value={etatContrat}
                        onChange={(e) =>
                          setDonnees((d) => ({
                            ...d,
                            etat_contrat: e.target.value,
                          }))
                        }
                      >
                        <option value="brouillon">Brouillon</option>
                        <option value="valide">Validé</option>
                        <option value="signe">Signé</option>
                      </select>{' '}
                      Validé ou signé, le contrat ne changera plus : une
                      modification créera un avenant.
                    </label>
                  )}
                </p>
                {donnees.avenant_de ? (
                  <p className="documents-note">
                    Avenant lié au contrat {String(donnees.avenant_de)}.
                  </p>
                ) : null}
                {etatOuverture === 'valide' && (
                  <button
                    type="button"
                    className="documents-bouton"
                    disabled={occupe}
                    onClick={() => void generer(true)}
                  >
                    Le client a signé
                  </button>
                )}{' '}
                {contratVerrouille && (
                  <button
                    type="button"
                    className="documents-bouton principal"
                    disabled={occupe}
                    onClick={() => void creerAvenant()}
                  >
                    Créer un avenant
                  </button>
                )}
              </div>
            )}
            {releve && (
              <div className="documents-proposition" role="note">
                <p>
                  Total des copies : <strong>{formaterMontant(releve.copies)}</strong>
                </p>
                {releve.aChoisir.map((i) => (
                  <p key={i} role="alert">
                    Ligne {i + 1} : le nouveau relevé est plus petit que
                    l’ancien. Choisis « Compteur remplacé » ou « Remis à zéro »
                    dans la colonne « Si nouveau plus petit ».
                  </p>
                ))}
              </div>
            )}
            <fieldset
              className="documents-sans-cadre"
              disabled={contratVerrouille}
            >
              {schema.champs
                .filter(
                  // Montrés au-dessus, avec l'état du contrat.
                  (c) => c.cle !== 'etat_contrat' && c.cle !== 'avenant_de',
                )
                .map(champFormulaire)}
              {schema.tableaux.map(tableauFormulaire)}
              {typeDoc === 'fiche_technique' && ficheFormulaire()}
            </fieldset>

            {typeDoc === 'devis' && (
              <fieldset className="documents-tableau">
                <legend>Nos produits</legend>
                <div className="documents-produits-recherche">
                  <input
                    type="search"
                    aria-label="Chercher un produit sur nos sites"
                    placeholder="Produit à chercher sur nos sites…"
                    value={motsProduit}
                    onChange={(e) => setMotsProduit(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') void chercherProduits(motsProduit, null)
                    }}
                  />
                  <label>
                    Quantité{' '}
                    <input
                      type="number"
                      min={1}
                      aria-label="Quantité du produit"
                      value={quantiteProduit}
                      onChange={(e) => setQuantiteProduit(Number(e.target.value) || 1)}
                    />
                  </label>
                  <button
                    type="button"
                    className="documents-bouton"
                    disabled={occupe || !motsProduit.trim()}
                    onClick={() => void chercherProduits(motsProduit, null)}
                  >
                    Chercher
                  </button>
                </div>
                {rechercheProduits && (
                  <p className="documents-note" role="status">
                    Recherche en cours sur nos sites…
                  </p>
                )}
                {messageProduits && (
                  <p className="documents-alerte" role="alert">
                    {messageProduits}
                  </p>
                )}
                {produits && (
                  <>
                    <div className="documents-filtres" style={{ marginTop: 10 }}>
                      <select
                        aria-label="Trier les produits"
                        value={triProduits}
                        onChange={(e) => setTriProduits(e.target.value)}
                      >
                        <option value="site">Ordre des sites</option>
                        <option value="prix-croissant">Prix croissant</option>
                        <option value="prix-decroissant">Prix décroissant</option>
                      </select>
                      <ChoixAffichage
                        affichage={etatProduits.affichage}
                        miniatures={produitsAvecPhoto}
                        surChoix={etatProduits.setAffichage}
                        etat={etatProduits}
                        libelle="Affichage des produits"
                      />
                    </div>
                    {etatProduits.total === 0 ? (
                      <p className="documents-note">
                        Aucun produit trouvé sur nos sites pour ces mots.
                      </p>
                    ) : etatProduits.affichage === 'detail' ? (
                      <div className="liste-detail-zone">
                        <table className="liste-detail">
                          <thead>
                            <tr>
                              <th>Nom</th>
                              <th>Prix</th>
                              <th>Site</th>
                              <th>Stock</th>
                              <th>Actions</th>
                            </tr>
                          </thead>
                          <tbody>
                            {etatProduits.affiches.map((p: any, i: number) => (
                              <tr key={`${p.lien}-${i}`}>
                                <td><strong>{p.nom}</strong></td>
                                <td>{prixProduit(p)}</td>
                                <td>{p.site}</td>
                                <td>{p.stock}</td>
                                <td className="liste-detail-actions">{actionsProduit(p)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : etatProduits.affichage === 'miniatures' ? (
                      <ul className="liste-miniatures">
                        {etatProduits.affiches.map((p: any, i: number) => (
                          <li key={`${p.lien}-${i}`} className="liste-miniature">
                            <div className="liste-miniature-image">
                              {p.image ? (
                                <img src={p.image} alt="" loading="lazy" referrerPolicy="no-referrer" />
                              ) : (
                                <span>Pas de photo</span>
                              )}
                            </div>
                            <span className="liste-miniature-titre">
                              <strong>{p.nom}</strong>
                              <br />
                              {prixProduit(p)}
                              <small> {p.site} · stock : {p.stock}</small>
                            </span>
                            <span className="liste-miniature-actions">{actionsProduit(p)}</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <ul className="documents-produits">
                        {etatProduits.affiches.map((p: any, i: number) => (
                          <li key={`${p.lien}-${i}`}>
                            <span>
                              <strong>{p.nom}</strong> — {prixProduit(p)}
                              <small>
                                {' '}
                                {p.site} · lu le {String(p.date_lecture).slice(0, 10)} ·
                                stock : {p.stock}
                              </small>
                            </span>
                            {actionsProduit(p)}
                          </li>
                        ))}
                      </ul>
                    )}
                    <BarrePages etat={etatProduits} libelle="Pages des produits" />
                    {(produits.erreurs ?? []).map((e: any) => (
                      <p key={e.site} className="documents-alerte">
                        {e.site} : {e.erreur}
                      </p>
                    ))}
                  </>
                )}
                {demandeHtTtc && (
                  <div className="documents-proposition" role="alertdialog" aria-label="Prix HT ou TTC">
                    <p>
                      Le prix de « {demandeHtTtc.nom} » sur {demandeHtTtc.site}{' '}
                      est-il HT ou TTC ? (jamais de TVA en double)
                    </p>
                    <button type="button" className="documents-bouton" onClick={() => void ajouterProduit(demandeHtTtc, 'ht')}>
                      Prix HT
                    </button>
                    <button type="button" className="documents-bouton" onClick={() => void ajouterProduit(demandeHtTtc, 'ttc')}>
                      Prix TTC
                    </button>
                    <button type="button" className="documents-bouton" onClick={() => setDemandeHtTtc(null)}>
                      Annuler
                    </button>
                  </div>
                )}
              </fieldset>
            )}

            <div className="documents-generer documents-signature-cases">
              <label>
                <input
                  type="checkbox"
                  checked={casesSignature.signature}
                  disabled={signaturePresente !== null && !signaturePresente.signature}
                  onChange={(e) =>
                    setCasesSignature((c) => ({ ...c, signature: e.target.checked }))
                  }
                />{' '}
                Ajouter ma signature
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={casesSignature.cachet}
                  disabled={signaturePresente !== null && !signaturePresente.cachet}
                  onChange={(e) =>
                    setCasesSignature((c) => ({ ...c, cachet: e.target.checked }))
                  }
                />{' '}
                Ajouter le cachet
              </label>
              {signaturePresente !== null &&
                (!signaturePresente.signature || !signaturePresente.cachet) && (
                  <button
                    type="button"
                    className="documents-lien"
                    onClick={ouvrirSignature}
                  >
                    {!signaturePresente.signature && !signaturePresente.cachet
                      ? 'Aucune signature ni cachet enregistré : les créer'
                      : !signaturePresente.signature
                        ? 'Aucune signature enregistrée : la créer'
                        : 'Aucun cachet enregistré : le créer'}
                  </button>
                )}
            </div>
            <div className="documents-generer">
              <label>
                <input
                  type="checkbox"
                  checked={formats.word}
                  onChange={(e) => setFormats((f) => ({ ...f, word: e.target.checked }))}
                />{' '}
                Word
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={formats.pdf}
                  onChange={(e) => setFormats((f) => ({ ...f, pdf: e.target.checked }))}
                />{' '}
                PDF
              </label>
              {excelDisponible(typeDoc) && (
                <label>
                  <input
                    type="checkbox"
                    checked={formats.excel}
                    onChange={(e) => setFormats((f) => ({ ...f, excel: e.target.checked }))}
                  />{' '}
                  Excel
                </label>
              )}
              <button
                type="button"
                className="documents-bouton principal"
                disabled={occupe || manquants.length > 0 || contratVerrouille}
                onClick={() => void generer()}
              >
                Générer
              </button>
            </div>
            {resultat && (
              <div
                className="documents-resultat"
                role="status"
                ref={montrer}
              >
                <p>
                  <strong>{resultat.titre}</strong> créé.
                  {resultat.note ? ` ${resultat.note}` : ''}
                </p>
                {(resultat.avertissements ?? []).map((a: string) => (
                  <p key={a} className="documents-alerte">
                    {a}
                  </p>
                ))}
                <span className="documents-actions">{boutonsFichier(resultat.fichiers)}</span>
                {propositionSuivi && (
                  <p>
                    SAM propose une ligne de suivi.{' '}
                    <button type="button" className="documents-bouton" onClick={() => changerOnglet('suivi')}>
                      Voir la proposition
                    </button>
                  </p>
                )}
              </div>
            )}
          </div>
          <div className="documents-apercu">
            <ApercuA4 html={apercu} />
          </div>
        </div>
      )}
      <Ondes />
      </div>

      {tableurMonte && (
        <div className="doc-tableur" hidden={onglet !== 'tableur'}>
        <Tableur
          visible={visible && onglet === 'tableur'}
          surDemanderSam={(texte) => {
            const parti = surDemanderSam(texte, true) !== false
            if (parti) setDemandeTableur(true)
            return parti
          }}
          etatSam={etatSam}
          propositionSam={demandeTableur ? propositionSam : null}
          surPropositionSamTraitee={() => {
            setDemandeTableur(false)
            surPropositionSamTraitee()
          }}
          surLireDocument={surLireDocument}
          surCreerDevis={async (lignes) => {
            changerOnglet('documents')
            setOccupe(true)
            const r = await app.DocumentsOutil('formulaire', { type: 'devis' })
            setOccupe(false)
            if (r.erreur) {
              setMessage(r.erreur)
              return
            }
            const aujourdhui = new Date().toISOString().slice(0, 10)
            const d = donneesNouvelles('devis', r as SchemaFormulaire, aujourdhui)
            d.lignes = lignes
            await ouvrirEdition('devis', d, '', '', null)
            setMessage('Devis créé depuis le tableur : vérifiez le client et les prix.')
          }}
        />
        </div>
      )}
    </div>
  )
}
