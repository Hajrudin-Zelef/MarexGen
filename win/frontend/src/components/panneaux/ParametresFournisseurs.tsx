// Paramètres > API et Modèles (lot 15) : une carte par fournisseur,
// « En ligne » puis « Sur mon PC ». L'état réel (clé, source, même URL)
// vient du binding Go FournisseursEtat ; les réglages (actif, URL,
// 2 modèles, contexte, délai) persistent via surParametre('fournisseurs').
// La clé saisie part seulement vers le binding (DPAPI côté Go), n'est
// jamais réaffichée : seul l'indice (4 derniers caractères au plus)
// revient. Tester seulement au clic, jamais automatiquement.
// Quatre onglets : Modèle de SAM, Clés, Sur mon PC, Autre PC. Une carte
// repliée ne montre que l'essentiel ; ses champs s'ouvrent avec « Régler ».
import { useEffect, useRef, useState } from 'react'
import { app } from '../../wails'
import type { FournisseurEtat, ResultatTestFournisseur } from '../../wails'
import {
  FOURNISSEURS_DEFAUT, FOURNISSEURS_INFO, MODELES_OPENROUTER, hoteDe, libelleEtatFournisseur,
} from '../../parametres'
import { FOURNISSEURS_ACTIVATION, MOTEURS_RECHERCHE } from '../../activation'
import type { FournisseurReglage, Parametres } from '../../parametres'
import { grouper } from './Modeles'
import type { Modele } from './Modeles'

interface Brouillon {
  actif: boolean
  url: string
  modele1: string
  modele2: string
  contexte: number
  delai: number
}

function formaterDuree(ms: number): string {
  if (!ms) return '0 ms'
  if (ms < 1000) return `${Math.round(ms)} ms`
  return `${(ms / 1000).toFixed(1).replace('.', ',')} s`
}

function reglageDe(parametres: Parametres, id: string): FournisseurReglage {
  const base = FOURNISSEURS_DEFAUT[id] as FournisseurReglage
  const actuel = parametres.fournisseurs?.[id]
  if (!actuel) return base
  return {
    actif: actuel.actif ?? base.actif,
    url: actuel.url ?? base.url,
    modeles: [actuel.modeles?.[0] ?? '', actuel.modeles?.[1] ?? ''],
    contexte: actuel.contexte ?? base.contexte,
    delai: actuel.delai ?? base.delai,
  }
}

// État synthétisé hors binding (dev, tests, ancienne appli) : les
// cartes restent utilisables depuis les réglages, sans inventer d'état
// de clé.
function etatsDepuisReglages(parametres: Parametres): FournisseurEtat[] {
  const reglages = FOURNISSEURS_INFO.map((info) => ({ info, reglage: reglageDe(parametres, info.id) }))
  return reglages.map(({ info, reglage }) => ({
    id: info.id,
    nom: info.nom,
    groupe: info.groupe,
    url: reglage.url,
    modeles: reglage.modeles,
    actif: reglage.actif,
    etat: reglage.actif ? '' : 'eteint',
    indice_cle: '',
    source_cle: '',
    meme_url:
      reglage.actif &&
      reglage.url.trim() !== '' &&
      reglages.some(
        (autre) =>
          autre.info.id !== info.id &&
          autre.reglage.actif &&
          autre.reglage.url.trim() === reglage.url.trim(),
      ),
    contexte: reglage.contexte,
    delai: reglage.delai,
    message: '',
  }))
}

function brouillonDe(etat: FournisseurEtat): Brouillon {
  return {
    actif: etat.actif,
    url: etat.url ?? '',
    modele1: etat.modeles?.[0] ?? '',
    modele2: etat.modeles?.[1] ?? '',
    contexte: etat.contexte ?? 0,
    delai: etat.delai ?? 0,
  }
}

// Lot 19-1 : « Préparer un autre PC ». La clé est collée à la main,
// jamais prise dans le coffre ni les réglages, jamais préremplie, et
// effacée du champ dès la création. Le code n'est affiché qu'une fois.
// Limite : la personne qui reçoit la clé peut l'utiliser ; c'est la
// limite de dépense qui protège.
export function PreparerAutrePC() {
  const [nom, setNom] = useState('')
  const [fournisseur, setFournisseur] = useState(FOURNISSEURS_ACTIVATION[0]?.id ?? 'deepseek')
  const [cle, setCle] = useState('')
  const [moteur, setMoteur] = useState('')
  const [cleRecherche, setCleRecherche] = useState('')
  // Lot 19-3 : numéro du PC de la personne + type de licence. Remplis,
  // la licence part dans le fichier d'activation (un fichier + code) ;
  // vides, la personne demandera sa licence à part.
  const [numeroPC, setNumeroPC] = useState('')
  const [typeLicence, setTypeLicence] = useState('annuelle')
  const [enCours, setEnCours] = useState(false)
  const [erreur, setErreur] = useState('')
  const [resultat, setResultat] = useState<{ code: string; fichier: string } | null>(null)
  // Lot 19-2 : créer sans clé de recherche demande confirmation —
  // sinon SAM ne pourra pas chercher sur internet sur l'autre PC.
  const [confirmerSansCle, setConfirmerSansCle] = useState(false)
  // Lot 19-4, défaut 4 : numéro du PC + type de licence seulement sur
  // le PC du vendeur (cle-licence.enc présente, décidé côté Go) ; la
  // page demande elle-même le mot de passe de la clé s'il n'a pas
  // encore été donné (même flux que « Donner une licence »).
  const [vendeur, setVendeur] = useState(false)
  const [cleDeverrouillee, setCleDeverrouillee] = useState(false)
  const [motDePasseCle, setMotDePasseCle] = useState('')
  useEffect(() => {
    let vivant = true
    if (typeof app.LicenceVendeurEtat === 'function') {
      void app
        .LicenceVendeurEtat()
        .then((r) => {
          if (!vivant) return
          setVendeur(Boolean(r.visible))
          setCleDeverrouillee(Boolean(r.deverrouille))
        })
        .catch(() => undefined)
    }
    return () => {
      vivant = false
    }
  }, [])

  async function deverrouillerCle() {
    setErreur('')
    try {
      const r = await app.LicenceVendeurDeverrouiller(motDePasseCle)
      setMotDePasseCle('')
      if (r.erreur) {
        setErreur(r.erreur)
        return
      }
      setCleDeverrouillee(true)
    } catch {
      setMotDePasseCle('')
      setErreur("L'application ne répond pas.")
    }
  }

  async function creer(sansCleConfirme = false) {
    if (enCours) return
    setErreur('')
    if (!nom.trim()) {
      setErreur('Écris le nom de la personne.')
      return
    }
    if (!cle.trim()) {
      setErreur('Colle la clé à lui donner.')
      return
    }
    if (vendeur && numeroPC.trim() && !cleDeverrouillee) {
      setErreur('Donne d’abord le mot de passe de ta clé, ci-dessous.')
      return
    }
    if (Boolean(moteur) !== Boolean(cleRecherche.trim())) {
      setErreur('Recherche web : choisis un moteur et colle sa clé, ou laisse les deux vides.')
      return
    }
    if (!cleRecherche.trim() && !sansCleConfirme) {
      setConfirmerSansCle(true)
      return
    }
    setConfirmerSansCle(false)
    setEnCours(true)
    try {
      const r = await app.ActivationPreparer(
        nom.trim(), fournisseur, cle.trim(), moteur, cleRecherche.trim(),
        vendeur ? numeroPC.trim() : '',
        vendeur && numeroPC.trim() ? typeLicence : '',
      )
      if (r?.erreur || !r?.code) {
        setErreur(r?.erreur ?? 'Création refusée.')
        return
      }
      setResultat({ code: r.code, fichier: r.fichier ?? '' })
      setCle('')
      setCleRecherche('')
    } catch {
      setErreur("Création impossible : l'application ne répond pas.")
    } finally {
      setEnCours(false)
    }
  }

  return (
    <div className="fournisseur-carte">
      <h4>Préparer un autre PC</h4>
      <p className="parametres-note">
        Crée un fichier d’activation à donner à quelqu’un : il choisira son mot de passe,
        mettra le fichier et le code, et SAM marchera. Le fichier est valable 7 jours.
      </p>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="activation-nom">
          Nom de la personne
        </label>
        <input
          id="activation-nom"
          value={nom}
          onChange={(e) => setNom(e.target.value)}
          disabled={enCours}
        />
      </div>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="activation-fournisseur">
          Fournisseur
        </label>
        <select
          id="activation-fournisseur"
          value={fournisseur}
          onChange={(e) => setFournisseur(e.target.value)}
          disabled={enCours}
        >
          {FOURNISSEURS_ACTIVATION.map((f) => (
            <option key={f.id} value={f.id}>
              {f.nom}
            </option>
          ))}
        </select>
      </div>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="activation-cle">
          Clé à donner
        </label>
        <input
          id="activation-cle"
          type="password"
          autoComplete="off"
          placeholder="Coller la clé"
          value={cle}
          onChange={(e) => setCle(e.target.value)}
          disabled={enCours}
        />
        <p className="parametres-note">
          Crée une clé séparée pour cette personne, avec une limite de dépense.
          Elle pourra utiliser cette clé : c’est la limite de dépense qui te protège.
        </p>
      </div>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="activation-moteur">
          Recherche web (optionnel)
        </label>
        <select
          id="activation-moteur"
          value={moteur}
          onChange={(e) => setMoteur(e.target.value)}
          disabled={enCours}
        >
          <option value="">Aucune</option>
          {MOTEURS_RECHERCHE.map((m) => (
            <option key={m.id} value={m.id}>
              {m.nom}
            </option>
          ))}
        </select>
      </div>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="activation-cle-recherche">
          Clé de recherche web (optionnel)
        </label>
        <input
          id="activation-cle-recherche"
          type="password"
          autoComplete="off"
          placeholder="Coller la clé"
          value={cleRecherche}
          onChange={(e) => {
            setCleRecherche(e.target.value)
            setConfirmerSansCle(false)
          }}
          disabled={enCours}
        />
      </div>
      {vendeur && !cleDeverrouillee && (
        <div className="parametres-champ">
          <label className="parametres-label" htmlFor="activation-mdp-cle">
            Mot de passe de ta clé
          </label>
          <input
            id="activation-mdp-cle"
            type="password"
            autoComplete="off"
            value={motDePasseCle}
            onChange={(e) => setMotDePasseCle(e.target.value)}
            disabled={enCours}
          />
          <p className="parametres-note">
            Pour mettre la licence dans le fichier, ouvre ta clé de licence.
          </p>
          <div className="fournisseur-actions">
            <button
              type="button"
              disabled={enCours || !motDePasseCle}
              onClick={() => void deverrouillerCle()}
            >
              Ouvrir
            </button>
          </div>
        </div>
      )}
      {vendeur && (
      <>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="activation-numero-pc">
          Numéro de son PC (pour mettre la licence dans le fichier)
        </label>
        <input
          id="activation-numero-pc"
          value={numeroPC}
          placeholder="XXXX-XXXX-XXXX-XXXX"
          autoComplete="off"
          onChange={(e) => setNumeroPC(e.target.value)}
          disabled={enCours}
        />
        <p className="parametres-note">
          Il s’affiche sur son écran au premier lancement. Sans numéro, elle
          demandera sa licence à part.
        </p>
      </div>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="activation-type-licence">
          Licence
        </label>
        <select
          id="activation-type-licence"
          value={typeLicence}
          onChange={(e) => setTypeLicence(e.target.value)}
          disabled={enCours}
        >
          <option value="annuelle">Annuelle (365 jours)</option>
          <option value="vie">À vie</option>
        </select>
      </div>
      </>
      )}
      {erreur && (
        <p className="parametres-note" role="alert">
          {erreur}
        </p>
      )}
      {confirmerSansCle && (
        <div role="alert">
          <p className="parametres-note">
            Sans cette clé, SAM ne pourra pas chercher sur internet. Continuer ?
          </p>
          <div className="fournisseur-actions">
            <button type="button" disabled={enCours} onClick={() => void creer(true)}>
              Continuer sans clé
            </button>
            <button type="button" disabled={enCours} onClick={() => setConfirmerSansCle(false)}>
              Ajouter la clé
            </button>
          </div>
        </div>
      )}
      <div className="fournisseur-actions">
        <button type="button" disabled={enCours} onClick={() => void creer()}>
          {enCours ? 'Création…' : 'Créer'}
        </button>
      </div>
      {resultat && (
        <div role="status">
          <p className="parametres-note">
            Fichier créé{resultat.fichier ? ` : ${resultat.fichier}` : ''}. Code, affiché une
            seule fois :
          </p>
          <p className="code-activation">{resultat.code}</p>
          <p className="parametres-note">Donne le code autrement que le fichier.</p>
        </div>
      )}
    </div>
  )
}

interface ParametresFournisseursProps {
  parametres: Parametres
  surParametre: (cle: string, valeur: unknown) => void
  modeles?: Modele[] | null
  surChoisirModele?: (index: number) => void
}

type Onglet = 'modele' | 'cles' | 'pc' | 'autre'

const ONGLETS: readonly { id: Onglet; nom: string }[] = [
  { id: 'modele', nom: 'Modèle de SAM' },
  { id: 'cles', nom: 'Clés' },
  { id: 'pc', nom: 'Sur mon PC' },
  { id: 'autre', nom: 'Autre PC' },
]

const estOpenRouter = (m: Modele): boolean =>
  m.fournisseur_id ? m.fournisseur_id === 'openrouter' : m.fournisseur === 'OpenRouter'

export default function ParametresFournisseurs({
  parametres, surParametre, modeles = null, surChoisirModele,
}: ParametresFournisseursProps) {
  const [onglet, setOnglet] = useState<Onglet>('modele')
  const [ouvertes, setOuvertes] = useState<Record<string, boolean>>({})
  // Modèle OpenRouter demandé mais pas encore connu du pont : choisi dès
  // que la liste relue après l'écriture le contient.
  const [attendu, setAttendu] = useState<string | null>(null)
  const [etats, setEtats] = useState<FournisseurEtat[] | null>(null)
  const [brouillons, setBrouillons] = useState<Record<string, Brouillon>>({})
  const [cles, setCles] = useState<Record<string, string>>({})
  const [resultats, setResultats] = useState<Record<string, ResultatTestFournisseur>>({})
  const [catalogues, setCatalogues] = useState<Record<string, string[]>>({})
  const [messages, setMessages] = useState<Record<string, string>>({})
  const [occupes, setOccupes] = useState<Record<string, boolean>>({})
  // Paramètres au premier rendu seulement : les brouillons ne doivent
  // pas être écrasés quand surParametre fait redescendre la prop.
  const parametresInitiaux = useRef(parametres)

  const chargerEtats = async (): Promise<FournisseurEtat[]> => {
    const secours = etatsDepuisReglages(parametresInitiaux.current)
    let recus: FournisseurEtat[] = []
    try {
      if (typeof app.FournisseursEtat === 'function') {
        recus = (await app.FournisseursEtat()).fournisseurs ?? []
      }
    } catch {
      recus = []
    }
    if (recus.length === 0) return secours
    // Ordre d'affichage fixe ; un fournisseur absent de la réponse
    // retombe sur ses réglages plutôt que de disparaître.
    return FOURNISSEURS_INFO.map(
      (info) => recus.find((f) => f.id === info.id) ?? (secours.find((f) => f.id === info.id) as FournisseurEtat),
    )
  }

  useEffect(() => {
    let vivant = true
    void chargerEtats().then((liste) => {
      if (!vivant) return
      setEtats(liste)
      setBrouillons(Object.fromEntries(liste.map((f) => [f.id, brouillonDe(f)])))
    })
    return () => {
      vivant = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!attendu || !modeles) return
    const index = modeles.findIndex((m) => estOpenRouter(m) && m.label === attendu)
    if (index < 0) return
    setAttendu(null) // oxlint-disable-line react/set-state-in-effect
    if (!modeles[index]?.prioritaire) surChoisirModele?.(index)
  }, [attendu, modeles, surChoisirModele])

  const message = (id: string, texte: string) =>
    setMessages((p) => ({ ...p, [id]: texte }))
  const occupe = (id: string, valeur: boolean) =>
    setOccupes((p) => ({ ...p, [id]: valeur }))
  const majBrouillon = (id: string, maj: Partial<Brouillon>) =>
    setBrouillons((p) => ({ ...p, [id]: { ...(p[id] as Brouillon), ...maj } }))

  async function enregistrer(etat: FournisseurEtat) {
    const brouillon = brouillons[etat.id]
    if (!brouillon) return
    const cleSaisie = (cles[etat.id] ?? '').trim()
    const url = brouillon.url.trim()
    if (url && hoteDe(url) === null) {
      message(etat.id, 'URL illisible : vérifie son écriture (https://… ou http://127.0.0.1:…).')
      return
    }
    // Une clé ne part que vers l'URL de son fournisseur : si l'hôte
    // change alors qu'une clé de l'appli existe, elle ne suit pas en
    // silence — ressaisie exigée avant tout enregistrement.
    const ancienHote = hoteDe(etat.url)
    const nouvelHote = hoteDe(url)
    if (
      etat.source_cle === 'appli' &&
      ancienHote &&
      nouvelHote &&
      ancienHote !== nouvelHote &&
      !cleSaisie
    ) {
      message(
        etat.id,
        `L'hôte change (${ancienHote} → ${nouvelHote}) : la clé enregistrée dans l'appli ne sera pas envoyée au nouvel hôte. Ressaisis la clé pour ce nouvel hôte, puis Enregistrer.`,
      )
      return
    }
    occupe(etat.id, true)
    try {
      const base = { ...FOURNISSEURS_DEFAUT, ...(parametres.fournisseurs ?? {}) }
      surParametre('fournisseurs', {
        ...base,
        [etat.id]: {
          actif: brouillon.actif,
          url,
          modeles: [brouillon.modele1.trim(), brouillon.modele2.trim()],
          contexte: brouillon.contexte,
          delai: brouillon.delai,
        } satisfies FournisseurReglage,
      })
      if (cleSaisie) {
        const r = await app.FournisseurCleEnregistrer(
          etat.id,
          cleSaisie,
          nouvelHote ?? hoteDe(FOURNISSEURS_DEFAUT[etat.id]?.url ?? '') ?? ancienHote ?? '',
        )
        setCles((p) => ({ ...p, [etat.id]: '' }))
        if (!r.enregistree) {
          message(etat.id, r.erreur ?? 'Réglages enregistrés, mais la clé a été refusée.')
          return
        }
        setEtats((p) =>
          (p ?? []).map((f) =>
            f.id === etat.id ? { ...f, indice_cle: r.indice, source_cle: 'appli' as const } : f,
          ),
        )
      }
      setEtats((p) =>
        (p ?? []).map((f) =>
          f.id === etat.id
            ? {
                ...f,
                actif: brouillon.actif,
                url,
                modeles: [brouillon.modele1.trim(), brouillon.modele2.trim()] as [string, string],
                contexte: brouillon.contexte,
                delai: brouillon.delai,
              }
            : f,
        ),
      )
      message(etat.id, 'Enregistré.')
    } finally {
      occupe(etat.id, false)
    }
  }

  // « Utiliser » un modèle OpenRouter : déjà configuré → choisi tout de
  // suite ; sinon il prend la place du modèle 2 (le modèle 1 reste en
  // secours) et il est choisi au retour de la liste.
  function utiliserOpenRouter(id: string) {
    const index = (modeles ?? []).findIndex((m) => estOpenRouter(m) && m.label === id)
    if (index >= 0) {
      setAttendu(null)
      surChoisirModele?.(index)
      return
    }
    const etat = (etats ?? []).find((f) => f.id === 'openrouter')
    if (!etat) return
    const paire: [string, string] = [etat.modeles?.[0] ?? '', id]
    setAttendu(id)
    setEtats((p) => (p ?? []).map((f) => (f.id === etat.id ? { ...f, modeles: paire } : f)))
    majBrouillon(etat.id, { modele2: id })
    surParametre('fournisseurs', {
      ...FOURNISSEURS_DEFAUT,
      ...(parametres.fournisseurs ?? {}),
      [etat.id]: {
        actif: etat.actif,
        url: etat.url ?? '',
        modeles: paire,
        contexte: etat.contexte ?? 0,
        delai: etat.delai ?? 0,
      } satisfies FournisseurReglage,
    })
  }

  async function tester(etat: FournisseurEtat) {
    occupe(etat.id, true)
    try {
      const r = await app.FournisseurTester(etat.id)
      setResultats((p) => ({ ...p, [etat.id]: r }))
      if (r.catalogue.length > 0) {
        setCatalogues((p) => ({ ...p, [etat.id]: r.catalogue }))
      }
    } finally {
      occupe(etat.id, false)
    }
  }

  async function revenirAuCoffre(etat: FournisseurEtat) {
    occupe(etat.id, true)
    try {
      const r = await app.FournisseurCleSupprimer(etat.id)
      if (r.erreur) {
        message(etat.id, r.erreur)
        return
      }
      // Relecture : l'indice affiché redevient celui du coffre.
      const liste = await chargerEtats()
      setEtats(liste)
      message(etat.id, 'Clé de l’appli retirée : retour à la clé du coffre.')
    } finally {
      occupe(etat.id, false)
    }
  }

  const relais = parametres.relais_modele === 'arret' ? 'arret' : 'relais'
  const modeleDocuments = parametres.modele_documents ?? ''
  // Modèles configurés (brouillons courants) pour « Modèle pour les
  // documents » : valeur « fournisseur/modèle », sans effet pour
  // l'instant (prêt pour le lot 18).
  const optionsDocuments = FOURNISSEURS_INFO.flatMap((info) => {
    const brouillon = brouillons[info.id]
    const modeles = brouillon
      ? [brouillon.modele1.trim(), brouillon.modele2.trim()]
      : reglageDe(parametres, info.id).modeles
    return modeles
      .filter((m) => m !== '')
      .map((m) => ({
        valeur: `${info.id}/${m}`,
        libelle: `${m} · ${info.nom}${info.groupe === 'pc' ? ' · Sur mon PC' : ''}`,
      }))
  })

  const carte = (etat: FournisseurEtat) => {
    const brouillon = brouillons[etat.id] ?? brouillonDe(etat)
    const catalogue = catalogues[etat.id] ?? []
    const suggestions =
      catalogue.length > 0 ? catalogue : etat.id === 'openrouter' ? MODELES_OPENROUTER.map((m) => m.id) : []
    const ouverte = ouvertes[etat.id] === true
    const resume = (etat.modeles ?? []).filter((m) => m !== '').join(' · ')
    const resultat = resultats[etat.id]
    const enCours = occupes[etat.id] === true
    const modifie =
      brouillon.actif !== etat.actif ||
      brouillon.url.trim() !== (etat.url ?? '') ||
      brouillon.modele1.trim() !== (etat.modeles?.[0] ?? '') ||
      brouillon.modele2.trim() !== (etat.modeles?.[1] ?? '')
    const memeUrlLocale =
      brouillon.actif &&
      brouillon.url.trim() !== '' &&
      (etats ?? []).some(
        (autre) =>
          autre.id !== etat.id &&
          (brouillons[autre.id]?.actif ?? autre.actif) &&
          (brouillons[autre.id]?.url.trim() ?? autre.url) === brouillon.url.trim(),
      )
    return (
      <div key={etat.id} className="fournisseur-carte" data-fournisseur={etat.id}>
        <div className="fournisseur-tete">
          <span className="parametres-label">{etat.nom}</span>
          <span className="fournisseur-etat" data-etat={etat.etat}>
            {libelleEtatFournisseur(etat.etat)}
          </span>
          <button
            type="button"
            className="fournisseur-regler"
            aria-expanded={ouverte}
            aria-label={`${ouverte ? 'Fermer' : 'Régler'} ${etat.nom}`}
            onClick={() => setOuvertes((p) => ({ ...p, [etat.id]: !ouverte }))}
          >
            {ouverte ? 'Fermer' : 'Régler'}
          </button>
        </div>
        {etat.message && <p className="parametres-note">{etat.message}</p>}
        {(etat.meme_url || memeUrlLocale) && (
          <p className="parametres-note" role="status">
            Même URL qu’une autre IA activée : un seul serveur répondra sur cette adresse
            (llama.cpp, Strata et Basalt partagent le port 8080 par défaut).
          </p>
        )}
        {!ouverte ? (
          <p className="fournisseur-resume">
            {etat.indice_cle ? `Clé ${etat.indice_cle} · ` : ''}
            {resume || 'Aucun modèle'}
          </p>
        ) : (
          <>
            <div className="fournisseur-actif">
              <button
                type="button"
                className="parametres-bascule"
                aria-pressed={brouillon.actif}
                aria-label={`Activer ${etat.nom}`}
                onClick={() => majBrouillon(etat.id, { actif: !brouillon.actif })}
              >
                {brouillon.actif ? 'Actif' : 'Éteint'}
              </button>
            </div>
            <div className="parametres-champ">
              <label className="parametres-label" htmlFor={`fourn-cle-${etat.id}`}>
                {etat.indice_cle
                  ? `Clé ${etat.source_cle === 'coffre' ? 'du coffre' : 'de l’appli'} : ${etat.indice_cle}`
                  : etat.groupe === 'pc'
                    ? 'Clé (facultative)'
                    : 'Clé API'}
              </label>
              <input
                id={`fourn-cle-${etat.id}`}
                type="password"
                autoComplete="off"
                aria-label={`Clé de ${etat.nom}`}
                placeholder={etat.indice_cle ? 'Nouvelle clé (vide = garder)' : 'Coller la clé'}
                value={cles[etat.id] ?? ''}
                onChange={(e) => setCles((p) => ({ ...p, [etat.id]: e.target.value }))}
              />
              {etat.source_cle === 'appli' && (
                <button type="button" disabled={enCours} onClick={() => void revenirAuCoffre(etat)}>
                  Revenir à la clé du coffre
                </button>
              )}
            </div>
            {([1, 2] as const).map((rang) => (
              <div className="parametres-champ" key={rang}>
                <label className="parametres-label" htmlFor={`fourn-modele${rang}-${etat.id}`}>
                  Modèle {rang}
                </label>
                <input
                  id={`fourn-modele${rang}-${etat.id}`}
                  aria-label={`Modèle ${rang} de ${etat.nom}`}
                  list={suggestions.length > 0 ? `fourn-catalogue-${etat.id}` : undefined}
                  value={rang === 1 ? brouillon.modele1 : brouillon.modele2}
                  onChange={(e) =>
                    majBrouillon(etat.id, rang === 1 ? { modele1: e.target.value } : { modele2: e.target.value })
                  }
                />
              </div>
            ))}
            {suggestions.length > 0 && (
              <datalist id={`fourn-catalogue-${etat.id}`}>
                {suggestions.map((m) => (
                  <option key={m} value={m} />
                ))}
              </datalist>
            )}
            {catalogue.length > 0 && (
              <p className="parametres-note">
                Catalogue lu au test : {catalogue.length} modèle{catalogue.length > 1 ? 's' : ''} —
                choisis dans la liste ou saisis à la main.
              </p>
            )}
            <details className="fournisseur-avance">
              <summary>Avancé</summary>
              <div className="parametres-champ">
                <label className="parametres-label" htmlFor={`fourn-url-${etat.id}`}>
                  URL de base
                </label>
                <input
                  id={`fourn-url-${etat.id}`}
                  aria-label={`URL de ${etat.nom}`}
                  value={brouillon.url}
                  onChange={(e) => majBrouillon(etat.id, { url: e.target.value })}
                />
              </div>
              {etat.groupe === 'pc' && (
                <div className="fournisseur-nombres">
                  <div className="parametres-champ">
                    <label className="parametres-label" htmlFor={`fourn-contexte-${etat.id}`}>
                      Contexte (jetons)
                    </label>
                    <input
                      id={`fourn-contexte-${etat.id}`}
                      type="number"
                      min={512}
                      step={512}
                      aria-label={`Contexte de ${etat.nom}`}
                      value={brouillon.contexte}
                      onChange={(e) => majBrouillon(etat.id, { contexte: Number(e.target.value) })}
                    />
                  </div>
                  <div className="parametres-champ">
                    <label className="parametres-label" htmlFor={`fourn-delai-${etat.id}`}>
                      Délai max (secondes)
                    </label>
                    <input
                      id={`fourn-delai-${etat.id}`}
                      type="number"
                      min={5}
                      max={3600}
                      aria-label={`Délai de ${etat.nom}`}
                      value={brouillon.delai}
                      onChange={(e) => majBrouillon(etat.id, { delai: Number(e.target.value) })}
                    />
                  </div>
                </div>
              )}
            </details>
            <div className="fournisseur-actions">
              <button
                type="button"
                aria-label={`Tester ${etat.nom}`}
                disabled={enCours}
                onClick={() => void tester(etat)}
              >
                Tester
              </button>
              <button
                type="button"
                aria-label={`Enregistrer ${etat.nom}`}
                disabled={enCours}
                onClick={() => void enregistrer(etat)}
              >
                Enregistrer
              </button>
            </div>
            {modifie && (
              <p className="parametres-note">
                Modifications non enregistrées : Tester porte sur la configuration enregistrée.
              </p>
            )}
            {resultat && (
              <p className="parametres-note" role="status">
                Test : {libelleEtatFournisseur(resultat.etat)}
                {resultat.message ? ` — ${resultat.message}` : ''}
                {resultat.modele ? ` · Modèle : ${resultat.modele}` : ''}
                {resultat.duree_ms ? ` · Durée : ${formaterDuree(resultat.duree_ms)}` : ''}
              </p>
            )}
            {messages[etat.id] && (
              <p className="parametres-note" role="alert">
                {messages[etat.id]}
              </p>
            )}
          </>
        )}
      </div>
    )
  }

  const actif = (modeles ?? []).find((m) => m.prioritaire)
  const cleOpenRouter = (modeles ?? []).some(estOpenRouter)
  const lignesOpenRouter = [
    ...MODELES_OPENROUTER,
    ...(modeles ?? [])
      .filter((m) => estOpenRouter(m) && !MODELES_OPENROUTER.some((o) => o.id === m.label))
      .map((m) => ({ id: m.label, nom: m.label })),
  ]

  const ligne = (cle: string, nom: string, detail: string, utilise: boolean, choisir: () => void, bloque = false) => (
    <li key={cle} className={utilise ? 'utilise' : undefined}>
      <span className="modele-noms">
        <span className="modele-nom">{nom}</span>
        {detail && <span className="modele-detail">{detail}</span>}
      </span>
      {utilise ? (
        <span className="modele-utilise">Utilisé</span>
      ) : (
        <button
          type="button"
          className="bouton-choisir-modele"
          aria-label={`Choisir ${nom}`}
          disabled={bloque}
          onClick={choisir}
        >
          Utiliser
        </button>
      )}
    </li>
  )

  return (
    <>
      <div className="parametres-segments fournisseur-onglets" role="group" aria-label="Parties de la page">
        {ONGLETS.map((o) => (
          <button key={o.id} type="button" aria-pressed={onglet === o.id} onClick={() => setOnglet(o.id)}>
            {o.nom}
          </button>
        ))}
      </div>

      {onglet === 'modele' && (
        <>
          {!modeles ? (
            <p className="panneau-vide">Chargement des modèles…</p>
          ) : (
            <>
              <p className="parametres-note" role="status">
                {attendu
                  ? `Changement vers ${attendu}…`
                  : actif
                    ? `SAM utilise en ce moment : ${actif.label}`
                    : 'Aucun modèle prêt : ajoute une clé dans l’onglet « Clés ».'}
              </p>
              <h4>OpenRouter</h4>
              {!cleOpenRouter && (
                <p className="parametres-note">
                  Pour utiliser ces modèles, active OpenRouter et mets sa clé dans l’onglet « Clés ».
                </p>
              )}
              <ul className="modeles-liste">
                {lignesOpenRouter.map((m) =>
                  ligne(
                    m.id,
                    m.nom,
                    m.id === m.nom ? '' : m.id,
                    actif !== undefined && estOpenRouter(actif) && actif.label === m.id,
                    () => utiliserOpenRouter(m.id),
                    !cleOpenRouter || attendu === m.id,
                  ),
                )}
              </ul>
              {grouper(modeles)
                .filter((g) => !g.entrees.some(({ modele }) => estOpenRouter(modele)))
                .map((g) => (
                  <section key={g.nom}>
                    <h4>
                      {g.nom}
                      {g.local ? ' (sur mon PC)' : ''}
                    </h4>
                    <ul className="modeles-liste">
                      {g.entrees.map(({ index, modele }) =>
                        ligne(`${modele.label}-${index}`, modele.label, '', modele.prioritaire, () => {
                          setAttendu(null)
                          surChoisirModele?.(index)
                        }),
                      )}
                    </ul>
                  </section>
                ))}
            </>
          )}
      <div className="parametres-champ">
        <span className="parametres-label">Si le modèle choisi échoue</span>
        <div className="parametres-segments" role="group" aria-label="Si le modèle choisi échoue">
          <button
            type="button"
            aria-pressed={relais === 'relais'}
            onClick={() => surParametre('relais_modele', 'relais')}
          >
            Prendre le relais
          </button>
          <button
            type="button"
            aria-pressed={relais === 'arret'}
            onClick={() => surParametre('relais_modele', 'arret')}
          >
            M’arrêter et me le dire
          </button>
        </div>
        <p className="parametres-note">
          En relais, un autre modèle répond et le chat le dit ; le modèle choisi reste choisi.
          Une IA « Sur mon PC » ne prend jamais le relais toute seule.
        </p>
      </div>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="modele-documents">
          Modèle pour les documents
        </label>
        <select
          id="modele-documents"
          value={modeleDocuments}
          onChange={(e) => surParametre('modele_documents', e.target.value)}
        >
          <option value="">Aucun (modèle du chat)</option>
          {modeleDocuments && !optionsDocuments.some((o) => o.valeur === modeleDocuments) && (
            <option value={modeleDocuments}>{modeleDocuments}</option>
          )}
          {optionsDocuments.map((o) => (
            <option key={o.valeur} value={o.valeur}>
              {o.libelle}
            </option>
          ))}
        </select>
        <p className="parametres-note">Enregistré pour plus tard, sans effet pour l’instant.</p>
      </div>
        </>
      )}

      {onglet === 'cles' &&
        (!etats ? (
          <p className="panneau-vide">Chargement des fournisseurs…</p>
        ) : (
          <>
            <h4>En ligne</h4>
            <p className="parametres-note">
              Une clé par fournisseur, jamais affichée en entier. Deux modèles chacun : ce sont eux
              que tu retrouves dans le chat.
            </p>
            {etats.filter((f) => f.groupe === 'ligne').map(carte)}
          </>
        ))}

      {onglet === 'pc' &&
        (!etats ? (
          <p className="panneau-vide">Chargement des fournisseurs…</p>
        ) : (
          <>
            <h4>IA sur mon PC</h4>
            <p className="parametres-note">
              IA locales éteintes par défaut : SAM ne les lance pas et ne les cherche pas au
              démarrage. Une IA locale ne répond que si tu la choisis dans le sélecteur du chat.
            </p>
            {etats.filter((f) => f.groupe === 'pc').map(carte)}
          </>
        ))}

      {/* Toujours monté : le code d'activation, affiché une seule fois,
          ne doit pas disparaître quand on change d'onglet. */}
      <div hidden={onglet !== 'autre'}>
        <PreparerAutrePC />
      </div>
    </>
  )
}
