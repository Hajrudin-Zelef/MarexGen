// Lot 19-56 : prix de vente de l'offre choisie, toujours à côté de la liste.
// Secret : la ligne du devis ne reçoit que désignation, détail, quantité et
// prix de vente HT, jamais l'achat, le transport, la douane ni la marge.
import { useEffect, useRef, useState } from 'react'
import { LogoSite } from './LogoSite'
import { prixOutil, type Offre } from './prixRecherche'
import { dateLisible, montant, nombre, saisir, type ReglagesPrix } from './prixFormat'

export interface LigneDevisPrix {
  designation: string
  detail: string
  quantite: number
  prix_unitaire: number
}

// Gardées d'une offre à l'autre : on compare avec les mêmes frais.
export interface SaisiesCalcul { quantite: string; transport: string; douane: string }

interface Props {
  offre: Offre
  reglages: ReglagesPrix
  brouillonDevisId: string
  logos: ReadonlyMap<string, string>
  saisies: SaisiesCalcul
  surSaisies: (s: SaisiesCalcul) => void
  surAjouterDevis: (ligne: LigneDevisPrix) => void
}

const texteDe = (v: unknown) => (typeof v === 'number' ? String(v) : '')

export default function PrixCalcul({
  offre, reglages, brouillonDevisId, logos, saisies, surSaisies, surAjouterDevis,
}: Props) {
  const { quantite, transport, douane } = saisies
  const [marge, setMarge] = useState(() => texteDe(reglages.marge_pct))
  const [categorie, setCategorie] = useState('')
  // La TVA réglée est celle du pays : pas pour un prix en euros ou en dollars.
  const [tvaAchat, setTvaAchat] = useState(() =>
    ((offre.devise ?? 'XOF') === 'XOF' ? texteDe(reglages.tva_achat_pct) : ''))
  const [taxeChoisie, setTaxeChoisie] = useState('')
  const [calcul, setCalcul] = useState<Record<string, any> | null>(null)
  const [ajoutOccupe, setAjoutOccupe] = useState(false)
  const [historique, setHistorique] = useState<Offre[] | null>(null)
  const [aOublier, setAOublier] = useState('')
  const [texteFournisseur, setTexteFournisseur] = useState('')
  const [erreur, setErreur] = useState('')
  const [message, setMessage] = useState('')
  const compteur = useRef(0)
  const zoneTexte = useRef<HTMLTextAreaElement | null>(null)

  const taxeConnue = offre.taxe === 'ht' || offre.taxe === 'ttc'
  const taxe = taxeConnue ? offre.taxe : taxeChoisie

  // Recalculé à chaque changement ; une réponse tardive est ignorée.
  useEffect(() => {
    const n = ++compteur.current
    if (typeof offre.prix !== 'number' || !taxe) {
      setCalcul(null)
      return
    }
    const valeurs = [transport, douane, marge, tvaAchat].map(saisir)
    if (valeurs.some((v) => v === null)) {
      setCalcul({ erreur: 'Vérifie les nombres saisis.' })
      return
    }
    const attente = setTimeout(() => {
      void prixOutil('calculer', {
        achat: offre.prix, devise: offre.devise ?? '', taxe, tva_achat_pct: valeurs[3],
        transport: valeurs[0], douane_pct: valeurs[1], marge_pct: valeurs[2],
        categorie: categorie.trim(), arrondi: reglages.arrondi ?? 100,
      }).then((r) => {
        if (compteur.current === n) setCalcul(r)
      }).catch(() => {
        if (compteur.current === n) setCalcul({ erreur: 'Calcul impossible pour le moment.' })
      })
    }, 120)
    return () => clearTimeout(attente)
  }, [offre, taxe, transport, douane, marge, categorie, tvaAchat, reglages.arrondi])

  const changerCategorie = (v: string) => {
    setCategorie(v)
    const trouvee = (reglages.marges_categories ?? []).find(
      (m) => m.categorie.trim().toLowerCase() === v.trim().toLowerCase())
    if (typeof trouvee?.marge_pct === 'number') setMarge(String(trouvee.marge_pct))
    else if (v.trim() === '') setMarge(texteDe(reglages.marge_pct))
  }

  const quantiteN = Number(quantite)
  const quantiteValide = Number.isInteger(quantiteN) && quantiteN > 0
  const venteHt = typeof calcul?.vente_ht === 'number' ? calcul.vente_ht : null

  const ajouterAuDevis = async () => {
    if (ajoutOccupe) return
    if (venteHt === null || !quantiteValide) {
      setErreur(quantiteValide ? 'Indique d’abord HT ou TTC et ta marge.' : 'Indique une quantité entière.')
      return
    }
    setAjoutOccupe(true)
    setErreur('')
    try {
      const r = await prixOutil('noter', {
        offres: [{
          ...offre,
          lien_devis: {
            brouillon_id: brouillonDevisId, designation: offre.designation,
            quantite: quantiteN, prix_unitaire: venteHt,
          },
        }],
      })
      if (r.erreur) {
        setErreur(String(r.erreur))
        return
      }
      surAjouterDevis({
        designation: offre.designation,
        detail: [offre.marque, offre.reference ? `Réf. ${offre.reference}` : ''].filter(Boolean).join(' · '),
        quantite: quantiteN,
        prix_unitaire: venteHt,
      })
      setMessage('Ligne ajoutée au devis.')
    } catch {
      setErreur("La ligne n'a pas pu être ajoutée, réessaie.")
    } finally {
      setAjoutOccupe(false)
    }
  }

  const voirHistorique = async () => {
    if (historique !== null) {
      setHistorique(null)
      return
    }
    setErreur('')
    const r = await prixOutil('historique', offre.cle ? { cle: offre.cle } : { mots: offre.designation })
      .catch(() => ({ erreur: 'Historique indisponible pour le moment.' }) as Record<string, any>)
    if (r.erreur) setErreur(String(r.erreur))
    else setHistorique(Array.isArray(r.offres) ? r.offres : [])
  }

  const oublier = async (id: string) => {
    setAOublier('')
    const r = await prixOutil('oublier', { id })
    if (r.erreur) setErreur(String(r.erreur))
    else setHistorique((h) => (h ?? []).filter((o) => o.id !== id))
  }

  const preparerMessage = () => {
    setMessage('')
    setTexteFournisseur((t) => (t ? '' :
      `Bonjour,\nJe cherche : ${offre.designation}` +
      `${offre.reference ? ` (référence ${offre.reference})` : ''}. ` +
      `Quantité : ${quantiteValide ? quantiteN : 1}.\n` +
      'Pouvez-vous m’indiquer votre prix (HT ou TTC), le délai et le coût ' +
      'de livraison ?\nMerci d’avance.'))
  }

  const copier = async () => {
    try {
      await navigator.clipboard.writeText(texteFournisseur)
      setMessage('Message copié. Rien n’est envoyé.')
    } catch {
      zoneTexte.current?.select()
      setMessage('Texte sélectionné : copie-le avec Ctrl+C. Rien n’est envoyé.')
    }
  }

  const champ = (id: string, libelle: string, valeur: string, surChange: (v: string) => void, vide = '') => (
    <div className="pv-champ">
      <label htmlFor={id}>{libelle}</label>
      <input
        id={id} type="text" inputMode="decimal" autoComplete="off" placeholder={vide}
        value={valeur} onChange={(e) => surChange(e.target.value)}
      />
    </div>
  )

  return (
    <section className="pv-calcul" aria-label="Prix de vente">
      <div className="pv-calcul-tete">
        {offre.url && <LogoSite nom={offre.fournisseur ?? ''} adresse={offre.url} logos={logos} />}
        <div>
          <h3>{offre.designation}</h3>
          <p>{[offre.fournisseur, `achat ${montant(offre)}`].filter(Boolean).join(' · ')}</p>
        </div>
      </div>

      {typeof offre.prix !== 'number' ? (
        <p className="pv-note">Le prix dépend du modèle : ouvre le site pour le choisir.</p>
      ) : (
        <>
          {taxeConnue ? (
            <p className="pv-note">Prix d’achat {offre.taxe === 'ht' ? 'HT' : 'TTC'}.</p>
          ) : (
            <div className="pv-choix" role="group" aria-label="Ce prix est HT ou TTC ?">
              {(['ht', 'ttc'] as const).map((t) => (
                <button type="button" key={t} aria-pressed={taxeChoisie === t} onClick={() => setTaxeChoisie(t)}>
                  Prix {t.toUpperCase()}
                </button>
              ))}
            </div>
          )}
          <div className="pv-champs">
            {champ('prix-quantite', 'Quantité', quantite, (v) => surSaisies({ ...saisies, quantite: v }))}
            {champ('prix-marge', 'Marge %', marge, setMarge)}
            {champ('prix-transport', 'Transport (FCFA)', transport, (v) => surSaisies({ ...saisies, transport: v }), 'non compris')}
            {champ('prix-douane', 'Douane %', douane, (v) => surSaisies({ ...saisies, douane: v }), 'non comprise')}
            {taxe === 'ttc' && champ('prix-tva', 'TVA achat %', tvaAchat, setTvaAchat)}
            {(reglages.marges_categories ?? []).length > 0 && (
              <div className="pv-champ">
                <label htmlFor="prix-categorie">Catégorie</label>
                <input
                  id="prix-categorie" type="text" list="prix-categories" autoComplete="off"
                  value={categorie} onChange={(e) => changerCategorie(e.target.value)}
                />
                <datalist id="prix-categories">
                  {(reglages.marges_categories ?? []).map((m) => <option key={m.categorie} value={m.categorie} />)}
                </datalist>
              </div>
            )}
          </div>

          <div className="pv-vente" aria-live="polite" aria-atomic="true">
            <span>Prix de vente HT</span>
            {venteHt !== null ? (
              <>
                <strong>{nombre(venteHt)} FCFA</strong>
                <small>
                  {[
                    typeof calcul?.benefice === 'number' ? `Bénéfice ${nombre(calcul.benefice)} FCFA` : '',
                    quantiteValide && quantiteN > 1 ? `${quantiteN} pièces : ${nombre(venteHt * quantiteN)} FCFA` : '',
                  ].filter(Boolean).join(' · ')}
                </small>
              </>
            ) : (
              <small>{calcul?.erreur ? String(calcul.erreur) : taxe ? 'Calcul…' : 'Choisis HT ou TTC pour calculer.'}</small>
            )}
          </div>
          {Array.isArray(calcul?.etapes) && calcul.etapes.length > 0 && (
            <details className="pv-detail">
              <summary>Détail du calcul</summary>
              <ul>{calcul.etapes.map((e: string) => <li key={e}>{e}</li>)}</ul>
            </details>
          )}
          {(calcul?.avertissements ?? []).length > 0 && (
            <p className="pv-note">À savoir : {calcul!.avertissements.join(', ')}.</p>
          )}
          <button type="button" className="documents-bouton principal pv-large" onClick={() => void ajouterAuDevis()}>
            Ajouter au devis
          </button>
        </>
      )}
      <div className="pv-duo">
        <button type="button" className="documents-bouton" aria-expanded={historique !== null} onClick={() => void voirHistorique()}>
          Historique
        </button>
        <button type="button" className="documents-bouton" aria-expanded={texteFournisseur !== ''} onClick={preparerMessage}>
          Lui écrire
        </button>
      </div>
      {erreur && <p className="pv-alerte" role="alert">{erreur}</p>}
      {message && <p className="pv-note" role="status">{message}</p>}

      {texteFournisseur && (
        <div className="pv-message">
          <label htmlFor="prix-message-fournisseur">Message à copier (rien n’est envoyé)</label>
          <textarea
            id="prix-message-fournisseur" ref={zoneTexte} rows={6}
            value={texteFournisseur} onChange={(e) => setTexteFournisseur(e.target.value)}
          />
          <button type="button" className="documents-bouton" onClick={() => void copier()}>Copier</button>
        </div>
      )}

      {historique !== null && (
        <ul className="pv-historique" aria-label="Historique des prix">
          {historique.length === 0 && <li className="pv-note">Aucun prix gardé pour ce produit.</li>}
          {historique.map((o, i) => (
            <li key={o.id ?? i}>
              <span>
                <strong>{montant(o)}</strong>
                {typeof o.evolution_pct === 'number' && o.evolution_pct !== 0 && (
                  <em>{o.evolution_pct > 0 ? '+' : ''}{nombre(o.evolution_pct)} %</em>
                )}
                <small>
                  {[
                    dateLisible(o.date), o.fournisseur, o.a_reverifier ? 'à revérifier' : '',
                    o.a_verifier || o.lu_par === 'sam' ? 'à vérifier' : '',
                  ].filter(Boolean).join(' · ')}
                </small>
              </span>
              {o.id && (aOublier === o.id ? (
                <span className="pv-oublier">
                  <button type="button" className="documents-lien" onClick={() => void oublier(o.id as string)}>Oublier</button>
                  <button type="button" className="documents-lien" onClick={() => setAOublier('')}>Garder</button>
                </span>
              ) : (
                <button
                  type="button" className="documents-lien" aria-label={`Oublier le prix du ${dateLisible(o.date)}`}
                  onClick={() => setAOublier(o.id as string)}
                >
                  Oublier
                </button>
              ))}
            </li>
          ))}
        </ul>
      )}
      <p className="pv-secret">Visible par toi seul.</p>
    </section>
  )
}
