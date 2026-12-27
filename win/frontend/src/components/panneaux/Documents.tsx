// Lot 18-2 (patch A) : volet Documents — nouveau (5 types), formulaire
// à gauche construit depuis le modèle, aperçu A4 à droite mis à jour
// pendant la saisie, tableaux (ajouter/retirer/déplacer/copier, totaux
// en direct), brouillon automatique, obligatoires signalés, Générer
// Word/PDF/Excel (devis), Demander à SAM (proposé avant acceptation),
// liste avec recherche et filtres, clients proposés, nos produits.
// Mêmes données que SAM : un document commencé avec SAM s'ouvre ici.
// Le Tableur arrive au patch B : sa place est dans la navigation.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { app } from '../../wails'
import type { Fichier } from '../../pieces'
import {
  appliquerOperationLigne,
  champsManquants,
  demandeSamPourChamp,
  donneesNouvelles,
  ecrireChemin,
  formaterMontant,
  ligneVideTableau,
  lireChemin,
  totauxDevis,
  type Donnees,
  type SchemaFormulaire,
} from '../../documents'
import IconeFichier, {
  IconeCrayon,
  IconeDupliquer,
  IconeImprimerVierge,
  IconeOeil,
} from '../IconeFichier'
import type { EtatSam } from './TableurPanneaux'
import { ONGLETS_DOCUMENTS, ecrireOnglet, lireOnglet } from '../../navigation'
import type { OngletDocuments } from '../../navigation'
import Suivi from './Suivi'
import Tableur from './Tableur'
import SignatureCachet from './SignatureCachet'
import './documents.css'

interface Props {
  visible: boolean
  surLireDocument: (f: Fichier) => void
  surOuvrirAvec: (f: Fichier) => void
  surAfficherDossier: (f: Fichier) => void
  // rester : la réponse s'affiche dans la page, sans aller au chat.
  surDemanderSam: (texte: string, rester?: boolean) => boolean | void
  etatSam?: EtatSam
  propositionSam: string | null
  surPropositionSamTraitee: () => void
}

const TYPES = [
  ['devis', 'Devis'],
  ['intervention', "Fiche d'intervention"],
  ['rapport', 'Rapport hebdomadaire'],
  ['reunion', 'Compte rendu de réunion'],
  ['visite', 'Rapport de visite'],
] as const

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

export default function Documents({
  visible,
  surLireDocument,
  surOuvrirAvec,
  surAfficherDossier,
  surDemanderSam,
  etatSam,
  propositionSam,
  surPropositionSamTraitee,
}: Props) {
  // Point 12 : dernier onglet retrouvé après redémarrage ; Suivi et
  // Tableur restent montés une fois ouverts (état conservé).
  const [onglet, setOnglet] = useState<OngletDocuments>(() =>
    lireOnglet('documents', ONGLETS_DOCUMENTS, 'documents'),
  )
  const [suiviMonte, setSuiviMonte] = useState(onglet === 'suivi')
  const [tableurMonte, setTableurMonte] = useState(onglet === 'tableur')
  const changerOnglet = (nouveau: OngletDocuments) => {
    setOnglet(nouveau)
    ecrireOnglet('documents', nouveau)
    if (nouveau === 'suivi') setSuiviMonte(true)
    if (nouveau === 'tableur') setTableurMonte(true)
  }
  const [demandeTableur, setDemandeTableur] = useState(false)
  const [vue, setVue] = useState<'liste' | 'edition' | 'signature'>('liste')
  // Retour de la page Signature : on revient où on était (la saisie en
  // cours n'est pas perdue) et on relit la présence signature/cachet.
  const [vueAvantSignature, setVueAvantSignature] =
    useState<'liste' | 'edition'>('liste')
  const ouvrirSignature = () => {
    setVueAvantSignature(vue === 'edition' ? 'edition' : 'liste')
    setVue('signature')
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

  const chargerListe = useCallback(async () => {
    const [r, b, c] = await Promise.all([
      app.DocumentsOutil('liste', {
        recherche,
        type: filtreType,
        client: filtreClient,
        annee: filtreAnnee ? Number(filtreAnnee) : undefined,
      }),
      app.DocumentsOutil('brouillons-lister', {}),
      app.DocumentsOutil('clients-lister', {}),
    ])
    if (r.erreur) setMessage(r.erreur)
    else setListe(r)
    setBrouillons(b.brouillons ?? [])
    setClients(c.clients ?? [])
  }, [recherche, filtreType, filtreClient, filtreAnnee])

  useEffect(() => {
    if (visible && vue === 'liste') void chargerListe() // oxlint-disable-line react/set-state-in-effect
  }, [visible, vue, chargerListe])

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
    if (r.html && numero === numeroApercu.current) setApercu(r.html)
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

  const ouvrirDocument = async (doc: any, dupliquer: boolean) => {
    const r = await app.DocumentsOutil('document-ouvrir', {
      chemin_json: doc.chemin_json,
    })
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    // Modifier : nouvelle version (base). Dupliquer : copie sans numéro.
    await ouvrirEdition(
      r.type,
      r.donnees ?? {},
      dupliquer ? '' : r.base,
      '',
      null,
      r.prix_a_verifier ?? [],
    )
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
    () => (typeDoc === 'devis' ? totauxDevis(donnees) : null),
    [typeDoc, donnees],
  )

  const generer = async () => {
    if (!schema || manquants.length > 0) return
    const choisis = [
      ...(formats.word ? ['word'] : []),
      ...(formats.pdf ? ['pdf'] : []),
      ...(formats.excel && typeDoc === 'devis' ? ['excel'] : []),
    ]
    if (choisis.length === 0) {
      setMessage('Choisis au moins un format (Word, PDF ou Excel).')
      return
    }
    setOccupe(true)
    window.clearTimeout(minuteurBrouillon.current)
    await enregistrerBrouillon()
    const contenu = donneesRef.current
    const r = await app.DocumentsOutil('creer', {
      type: typeDoc,
      ...contenu,
      ...(base ? { _base: base } : {}),
      ...(casesSignature.signature ? { _signature: true } : {}),
      ...(casesSignature.cachet ? { _cachet: true } : {}),
      _formats: choisis,
    })
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    setResultat(r)
    // Généré : les cases se décochent, le prochain document repart sans.
    setCasesSignature({ signature: false, cachet: false })
    setMessage('')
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
    const champ = document.querySelector<HTMLElement>(
      `[data-champ="${cle}"]`,
    )
    champ?.focus()
    champ?.scrollIntoView({ block: 'center' })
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
        {champ.genre === 'texte_long' ? (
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
                          {totaux?.lignes[i] !== null &&
                          totaux?.lignes[i] !== undefined
                            ? formaterMontant(totaux.lignes[i] as number)
                            : '—'}
                        </span>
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
                          type={colonne.genre === 'nombre' ? 'number' : 'text'}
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

  return (
    <div className="documents-volet">
      <div className="documents-barre">
        <div className="documents-onglets" role="tablist" aria-label="Documents et suivi">
          <button
            type="button"
            role="tab"
            aria-selected={onglet === 'documents'}
            className={onglet === 'documents' ? 'actif' : ''}
            onClick={() => changerOnglet('documents')}
          >
            Documents
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={onglet === 'suivi'}
            className={onglet === 'suivi' ? 'actif' : ''}
            onClick={() => changerOnglet('suivi')}
          >
            Suivi annuel
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={onglet === 'tableur'}
            className={onglet === 'tableur' ? 'actif' : ''}
            onClick={() => changerOnglet('tableur')}
          >
            Tableur
          </button>
        </div>
        <button
          type="button"
          className="documents-bouton"
          aria-pressed={vue === 'signature'}
          onClick={() => {
            changerOnglet('documents')
            if (vue === 'signature') fermerSignature()
            else ouvrirSignature()
          }}
        >
          Signature et cachet
        </button>
      </div>

      {onglet === 'documents' && vue === 'signature' && (
        <div className="documents-liste">
          <button
            type="button"
            className="documents-bouton"
            onClick={fermerSignature}
          >
            {vueAvantSignature === 'edition' ? '← Retour au document' : '← Liste'}
          </button>
          <SignatureCachet />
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

      {tableurMonte && (
        <div className="documents-onglet-contenu" hidden={onglet !== 'tableur'}>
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

      {onglet === 'documents' && vue === 'liste' && (
        <div className="documents-liste">
          <div className="documents-nouveau">
            <strong>Nouveau :</strong>
            {TYPES.map(([type, nom]) => (
              <button key={type} type="button" className="documents-bouton" disabled={occupe} onClick={() => void nouveau(type)}>
                {nom}
              </button>
            ))}
          </div>
          <div className="documents-filtres">
            <input
              type="search"
              aria-label="Rechercher un document"
              placeholder="Rechercher…"
              value={recherche}
              onChange={(e) => setRecherche(e.target.value)}
            />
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
          </div>
          {message && (
            <p className="documents-note" role="status">
              {message}
            </p>
          )}
          {(liste?.avertissements ?? []).map((a: string) => (
            <p key={a} className="documents-alerte" role="alert">
              {a}
            </p>
          ))}
          {brouillons.length > 0 && (
            <>
              <h4>Brouillons</h4>
              <ul className="documents-cartes">
                {brouillons.map((b) => (
                  <li key={b.id} className="documents-carte">
                    <IconeFichier extension=".docx" taille={22} />
                    <span className="documents-carte-titre">
                      {b.nom_type}
                      {b.client ? ` — ${b.client}` : ''}
                      {b.objet ? ` · ${b.objet}` : ''}
                      <small> modifié le {formaterDateDocument(b.modifie_le)}</small>
                    </span>
                    <span className="documents-actions">
                      <button type="button" className="documents-bouton" onClick={() => void ouvrirBrouillon(b.id)}>
                        Reprendre
                      </button>
                      <button
                        type="button"
                        className="documents-bouton"
                        onClick={async () => {
                          if (!window.confirm('Supprimer ce brouillon ?')) return
                          await app.DocumentsOutil('brouillon-supprimer', { id: b.id, confirme: true })
                          void chargerListe()
                        }}
                      >
                        Supprimer
                      </button>
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}
          <h4>Documents créés</h4>
          <ul className="documents-cartes">
            {(liste?.documents ?? []).map((doc: any) => (
              <li key={doc.chemin_json} className="documents-carte">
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
                  </small>
                  {(doc.signe?.signature || doc.signe?.cachet) && (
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
                  )}
                </span>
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
                </span>
              </li>
            ))}
            {(liste?.documents ?? []).length === 0 && (
              <li className="documents-note">Aucun document pour ces filtres.</li>
            )}
          </ul>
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
                  setVue('liste')
                }}
              >
                ← Liste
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
            <datalist id="documents-clients">
              {clients.map((c) => (
                <option key={c.id ?? c.nom} value={c.nom} />
              ))}
            </datalist>
            {schema.champs.map(champFormulaire)}
            {schema.tableaux.map(tableauFormulaire)}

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
                  <ul className="documents-produits">
                    {(produits.produits ?? []).map((p: any, i: number) => (
                      <li key={`${p.lien}-${i}`}>
                        <span>
                          <strong>{p.nom}</strong>
                          {p.prix !== null && p.prix !== undefined ? (
                            <>
                              {' '}
                              — {formaterMontant(p.prix)} F CFA{' '}
                              {p.prix_type === 'ht' ? 'HT' : p.prix_type === 'ttc' ? 'TTC' : '(HT ou TTC ?)'}
                              {p.prix_barre ? (
                                <s> {formaterMontant(p.prix_barre)} F CFA</s>
                              ) : null}
                            </>
                          ) : (
                            <> — prix non affiché</>
                          )}
                          <small>
                            {' '}
                            {p.site} · lu le {String(p.date_lecture).slice(0, 10)} ·
                            stock : {p.stock}
                          </small>
                        </span>
                        <button
                          type="button"
                          className="documents-bouton"
                          disabled={p.prix === null || p.prix === undefined}
                          onClick={() => void ajouterProduit(p)}
                        >
                          {cibleLigneProduit !== null ? 'Mettre ce prix' : 'Ajouter au devis'}
                        </button>
                      </li>
                    ))}
                    {(produits.produits ?? []).length === 0 && (
                      <li className="documents-note">
                        Aucun produit trouvé sur nos sites pour ces mots.
                      </li>
                    )}
                    {(produits.erreurs ?? []).map((e: any) => (
                      <li key={e.site} className="documents-alerte">
                        {e.site} : {e.erreur}
                      </li>
                    ))}
                  </ul>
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
              {typeDoc === 'devis' && (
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
                disabled={occupe || manquants.length > 0}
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
    </div>
  )
}
