// Lot 18-2 (patch A) : Suivi annuel — Travaux, Formations,
// Certifications, Résumé (calculé par le code, documents.py). Lignes
// ajoutées par SAM marquées et annulables ; export Excel/PDF par année,
// import Excel avec aperçu avant d'accepter. Données : data/suivi/.
import { useCallback, useEffect, useMemo, useState, useRef } from 'react'
import { useEntree } from './monpc-effets'
import { app } from '../../wails'
import { formaterMontant } from '../../documents'
import type { Fichier } from '../../pieces'
import IconeFichier from '../IconeFichier'
import {
  BarrePages,
  BoutonCorbeille,
  ChoixAffichage,
  QuestionSuppression,
  useListe,
} from '../Listes'
import { correspondRecherche } from '../../listes'

type Genre = 'travaux' | 'formations' | 'certifications'
type Vue = Genre | 'resume'
type Ligne = Record<string, any>

const COLONNES: Record<Genre, Array<{ cle: string; libelle: string; genre?: string }>> = {
  travaux: [
    { cle: 'date', libelle: 'Date', genre: 'date' },
    { cle: 'client', libelle: 'Client' },
    { cle: 'travail', libelle: 'Travail' },
    { cle: 'statut', libelle: 'Statut', genre: 'statut' },
    { cle: 'montant', libelle: 'Montant', genre: 'nombre' },
    { cle: 'reussite', libelle: 'Réussite', genre: 'reussite' },
    { cle: 'probleme', libelle: 'Problème rencontré' },
    { cle: 'solution', libelle: 'Solution' },
    { cle: 'type', libelle: 'Type' },
    { cle: 'numero_devis', libelle: 'N° de devis' },
    { cle: 'document', libelle: 'Document lié' },
  ],
  formations: [
    { cle: 'date', libelle: 'Date', genre: 'date' },
    { cle: 'formation', libelle: 'Formation' },
    { cle: 'organisme', libelle: 'Organisme' },
    { cle: 'statut', libelle: 'Statut', genre: 'statut' },
    { cle: 'heures', libelle: 'Heures', genre: 'nombre' },
    { cle: 'appris', libelle: 'Ce qui a été appris' },
  ],
  certifications: [
    { cle: 'nom', libelle: 'Nom' },
    { cle: 'organisme', libelle: 'Organisme' },
    { cle: 'statut', libelle: 'Statut', genre: 'statut' },
    { cle: 'date_obtenue', libelle: 'Date obtenue', genre: 'date' },
    { cle: 'date_expiration', libelle: "Date d'expiration", genre: 'date' },
    { cle: 'score', libelle: 'Score', genre: 'nombre' },
  ],
}

const STATUTS: Record<Genre, string[]> = {
  travaux: ['À faire', 'En cours', 'Terminé', 'Bloqué'],
  formations: ['À faire', 'En cours', 'Terminé', 'Bloqué'],
  certifications: ['À faire', 'En cours', 'Obtenue', 'Expirée'],
}
const REUSSITES = ['Réussi', 'Partiel', 'Échec']

// Affichage : dates 26/12/2026, document lié sans « .json ».
export function afficherCelluleSuivi(cle: string, genre: string | undefined, valeur: any): string {
  if (valeur === null || valeur === undefined) return ''
  const texte = String(valeur)
  if (genre === 'date') {
    const m = texte.match(/^(\d{4})-(\d{2})-(\d{2})/)
    if (m) return `${m[3]}/${m[2]}/${m[1]}`
  }
  if (cle === 'document') return texte.replace(/\.json$/i, '')
  return texte
}

interface Props {
  surLireDocument?: (f: Fichier) => void
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
  proposition?: Ligne | null
  surPropositionTraitee?: () => void
  recharger?: number
}

export default function Suivi({
  surLireDocument,
  surOuvrirAvec,
  surAfficherDossier,
  proposition,
  surPropositionTraitee,
  recharger = 0,
}: Props) {
  const [vue, setVue] = useState<Vue>('travaux')
  const page = useRef<HTMLDivElement | null>(null)
  useEntree(page, vue)
  const [annee, setAnnee] = useState(() => new Date().getFullYear())
  const [etat, setEtat] = useState<any>(null)
  const [message, setMessage] = useState('')
  const [edition, setEdition] = useState<{ genre: Genre; ligne: Ligne } | null>(null)
  const [annulation, setAnnulation] = useState<{ genre: Genre; ligne: Ligne } | null>(null)
  const [apercuImport, setApercuImport] = useState<any>(null)
  const [exportExiste, setExportExiste] = useState<string[] | null>(null)
  const [occupe, setOccupe] = useState(false)
  // Lot 18-4 B : bilan pour la direction, à la demande seulement.
  const [bilanOuvert, setBilanOuvert] = useState(false)
  const [bilanPeriode, setBilanPeriode] = useState('mois')
  // Mois choisi (ou un mois du trimestre) : le bilan porte souvent sur
  // le mois d'avant.
  const [bilanMois, setBilanMois] = useState(() => {
    const d = new Date()
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
  })
  const [bilanDebut, setBilanDebut] = useState('')
  const [bilanFin, setBilanFin] = useState('')
  const [bilanResultat, setBilanResultat] = useState<any>(null)
  // Lot 18-2 G : recherche, affichage et pages ; suppression confirmée
  // par la même question que partout (« Non » par défaut).
  const [recherche, setRecherche] = useState('')
  const [suppression, setSuppression] = useState<{
    genre: Genre
    ligne: Ligne
    nom: string
  } | null>(null)

  const charger = useCallback(async (a: number) => {
    const r = await app.DocumentsOutil('suivi-lire', { annee: a })
    if (r.erreur) setMessage(r.erreur)
    else setEtat(r)
  }, [])

  useEffect(() => {
    void charger(annee) // oxlint-disable-line react/set-state-in-effect
  }, [annee, charger, recharger])

  const lignesFiltrees = useMemo(() => {
    if (vue === 'resume' || !etat) return []
    const lignes: Ligne[] = etat[vue] ?? []
    return lignes.filter((ligne) =>
      correspondRecherche(
        COLONNES[vue]
          .map((c) => afficherCelluleSuivi(c.cle, c.genre, ligne[c.cle]))
          .join(' '),
        recherche,
      ),
    )
  }, [etat, vue, recherche])
  const etatListe = useListe('suivi', lignesFiltrees, {
    defaut: 'detail',
    cleFiltre: `${vue}|${annee}|${recherche}`,
  })

  const enregistrerLigne = async (genre: Genre, ligne: Ligne) => {
    setOccupe(true)
    const r = await app.DocumentsOutil('suivi-ecrire', { genre, ligne })
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return false
    }
    setEdition(null)
    await charger(annee)
    return true
  }

  const supprimerLigne = async (genre: Genre, ligne: Ligne) => {
    const r = await app.DocumentsOutil('suivi-supprimer', {
      genre,
      id: ligne.id,
      confirme: true,
    })
    if (r.erreur) setMessage(r.erreur)
    else {
      setAnnulation({ genre, ligne: r.supprimee })
      await charger(annee)
    }
  }

  const exporter = async (confirme: boolean) => {
    setOccupe(true)
    const r = await app.DocumentsOutil('suivi-exporter', {
      annee,
      formats: ['excel', 'pdf'],
      confirme,
    })
    setOccupe(false)
    if (r.existe) {
      setExportExiste(r.fichiers ?? [])
      return
    }
    setExportExiste(null)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    setMessage(`Suivi ${annee} exporté (Excel et PDF).`)
    const pdf = r.fichiers?.pdf
    if (pdf?.id && surLireDocument) {
      surLireDocument({ id: pdf.id, nom: pdf.nom, taille: pdf.taille, chemin: pdf.chemin })
    }
    void surOuvrirAvec
    void surAfficherDossier
  }

  const genererBilan = async (confirme: boolean) => {
    setOccupe(true)
    const rep = await app.DocumentsOutil('bilan', {
      periode: bilanPeriode,
      debut: bilanPeriode === 'dates' ? bilanDebut
        : bilanPeriode === 'annee' ? undefined : `${bilanMois}-01`,
      fin: bilanPeriode === 'dates' ? bilanFin : undefined,
      annee,
      confirme,
    })
    setOccupe(false)
    if (rep.erreur) {
      setMessage(rep.erreur)
      return
    }
    setBilanResultat(rep)
    if (rep.existe) {
      setMessage(`Le bilan existe déjà (${(rep.fichiers ?? []).join(', ')}).`)
    } else if (rep.note) setMessage(rep.note)
  }

  const importer = async () => {
    setOccupe(true)
    const r = await app.DocumentsImporterSuivi()
    setOccupe(false)
    if (r.erreur) setMessage(r.erreur)
    else if (r.lignes) setApercuImport(r)
  }

  const accepterImport = async () => {
    setOccupe(true)
    const r = await app.DocumentsOutil('suivi-importer-accepter', {
      lignes: apercuImport.lignes,
    })
    setOccupe(false)
    setApercuImport(null)
    if (r.erreur) setMessage(r.erreur)
    else {
      setMessage(
        `Import terminé : ${r.ajoutees} ligne(s) ajoutée(s), ${r.mises_a_jour} mise(s) à jour.`,
      )
      await charger(annee)
    }
  }

  const basculerReglage = async (actif: boolean) => {
    const r = await app.DocumentsOutil('suivi-reglage', {
      ajouter_sans_demander: actif,
    })
    if (r.erreur) setMessage(r.erreur)
    else await charger(annee)
  }

  if (!etat) {
    return <p className="documents-note">Chargement du suivi…</p>
  }
  const resume = etat.resume ?? {}

  const champEdition = (genre: Genre, colonne: { cle: string; libelle: string; genre?: string }) => {
    const valeur = edition?.ligne[colonne.cle] ?? ''
    const changer = (v: string) =>
      setEdition((e) => (e ? { ...e, ligne: { ...e.ligne, [colonne.cle]: v } } : e))
    if (colonne.genre === 'statut' || colonne.genre === 'reussite') {
      const options = colonne.genre === 'statut' ? STATUTS[genre] : REUSSITES
      return (
        <select
          aria-label={colonne.libelle}
          value={String(valeur)}
          onChange={(e) => changer(e.target.value)}
        >
          <option value="">—</option>
          {options.map((o) => (
            <option key={o} value={o}>
              {o}
            </option>
          ))}
        </select>
      )
    }
    return (
      <input
        aria-label={colonne.libelle}
        type={colonne.genre === 'date' ? 'date' : colonne.genre === 'nombre' ? 'number' : 'text'}
        value={String(valeur)}
        onChange={(e) => changer(e.target.value)}
      />
    )
  }

  const nomLigne = (ligne: Ligne) =>
    String(
      ligne.travail || ligne.formation || ligne.nom || ligne.client || 'Ligne du suivi',
    )
  const actionsLigne = (genre: Genre, ligne: Ligne) => (
    <span className="documents-actions">
      <button
        type="button"
        className="documents-bouton"
        onClick={() => setEdition({ genre, ligne: { ...ligne } })}
      >
        Modifier
      </button>
      <BoutonCorbeille
        nom={nomLigne(ligne)}
        onClick={() =>
          setSuppression({ genre, ligne, nom: nomLigne(ligne) })
        }
      />
    </span>
  )

  const tableau = (genre: Genre) => {
    const lignes = etatListe.affiches
    return (
      <div className="suivi-tableau-zone">
        <div className="documents-filtres">
          <input
            type="search"
            aria-label="Rechercher dans le suivi"
            placeholder="Rechercher…"
            value={recherche}
            onChange={(e) => setRecherche(e.target.value)}
          />
          <ChoixAffichage
            affichage={etatListe.affichage}
            surChoix={etatListe.setAffichage}
            etat={etatListe}
            libelle="Affichage du suivi"
          />
        </div>
        {etatListe.total === 0 ? (
          <p className="documents-note">
            {recherche
              ? 'Aucune ligne pour cette recherche.'
              : `Aucune ligne pour ${annee}.`}
          </p>
        ) : etatListe.affichage === 'detail' ? (
          <table className="suivi-tableau">
            <thead>
              <tr>
                {COLONNES[genre].map((c) => (
                  <th key={c.cle}>{c.libelle}</th>
                ))}
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {lignes.map((ligne) => (
                <tr key={ligne.id}>
                  {COLONNES[genre].map((c) => (
                    <td key={c.cle}>
                      {c.cle === 'montant' && typeof ligne[c.cle] === 'number'
                        ? `${formaterMontant(ligne[c.cle])} F CFA`
                        : afficherCelluleSuivi(c.cle, c.genre, ligne[c.cle])}
                      {c.cle === COLONNES[genre][1]?.cle && ligne.par_sam ? (
                        <span className="suivi-sam" title="Ligne ajoutée par SAM">
                          {' '}
                          SAM
                        </span>
                      ) : null}
                    </td>
                  ))}
                  <td className="suivi-actions">{actionsLigne(genre, ligne)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <ul className="documents-cartes">
            {lignes.map((ligne) => (
              <li key={ligne.id} className="documents-carte">
                <span className="documents-carte-titre">
                  {nomLigne(ligne)}
                  <small>
                    {' '}
                    {afficherCelluleSuivi('date', 'date', ligne.date || ligne.date_obtenue)}
                    {ligne.client ? ` · ${ligne.client}` : ''}
                    {ligne.statut ? ` · ${ligne.statut}` : ''}
                    {typeof ligne.montant === 'number'
                      ? ` · ${formaterMontant(ligne.montant)} F CFA`
                      : ''}
                  </small>
                  {ligne.par_sam ? (
                    <span className="suivi-sam" title="Ligne ajoutée par SAM">
                      {' '}
                      SAM
                    </span>
                  ) : null}
                </span>
                {actionsLigne(genre, ligne)}
              </li>
            ))}
          </ul>
        )}
        <BarrePages etat={etatListe} libelle="Pages du suivi" />
        <button
          type="button"
          className="documents-bouton"
          onClick={() =>
            setEdition({
              genre,
              ligne: { date: `${annee}-01-01`, statut: STATUTS[genre][0] },
            })
          }
        >
          Ajouter une ligne
        </button>
      </div>
    )
  }

  return (
    <div className="suivi" ref={page}>
      {suppression && (
        <QuestionSuppression
          nom={suppression.nom}
          avertissement="Attention : cette ligne du suivi sera supprimée. Tu pourras annuler juste après."
          surReponse={(oui) => {
            const cible = suppression
            setSuppression(null)
            if (oui) void supprimerLigne(cible.genre, cible.ligne)
          }}
        />
      )}
      <div className="documents-barre">
        <div className="documents-onglets" role="tablist" aria-label="Vues du suivi">
          {(
            [
              ['travaux', 'Travaux'],
              ['formations', 'Formations'],
              ['certifications', 'Certifications'],
              ['resume', 'Résumé'],
            ] as Array<[Vue, string]>
          ).map(([cle, libelle]) => (
            <button
              key={cle}
              type="button"
              role="tab"
              aria-selected={vue === cle}
              className={vue === cle ? 'actif' : ''}
              onClick={() => setVue(cle)}
            >
              {libelle}
            </button>
          ))}
        </div>
        <label className="documents-annee">
          Année{' '}
          <select
            aria-label="Année du suivi"
            value={annee}
            onChange={(e) => setAnnee(Number(e.target.value))}
          >
            {(etat.annees ?? [annee]).map((a: number) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        </label>
        <button type="button" className="documents-bouton" disabled={occupe} onClick={() => void exporter(false)}>
          <IconeFichier extension=".xlsx" taille={14} /> Exporter Excel et PDF
        </button>
        <button type="button" className="documents-bouton" disabled={occupe} onClick={() => void importer()}>
          Importer Excel…
        </button>
        <button
          type="button"
          className="documents-bouton"
          aria-pressed={bilanOuvert}
          onClick={() => setBilanOuvert(!bilanOuvert)}
        >
          Bilan
        </button>
        <label className="documents-reglage">
          <input
            type="checkbox"
            checked={Boolean(etat.reglages?.ajouter_sans_demander)}
            onChange={(e) => void basculerReglage(e.target.checked)}
          />{' '}
          Ajouter sans me demander
        </label>
      </div>

      {(etat.avertissements ?? []).map((a: string) => (
        <p key={a} className="documents-alerte" role="alert">
          {a}
        </p>
      ))}
      {message && (
        <p className="documents-note" role="status">
          {message}
        </p>
      )}
      {annulation && (
        <p className="documents-note" role="status">
          Ligne supprimée.{' '}
          <button
            type="button"
            onClick={() => {
              void enregistrerLigne(annulation.genre, annulation.ligne)
              setAnnulation(null)
            }}
          >
            Annuler la suppression
          </button>
        </p>
      )}
      {bilanOuvert && (
        <div className="documents-proposition" role="group"
          aria-label="Bilan pour la direction">
          <p><strong>Bilan pour la direction</strong> — une page A4,
            chiffres du suivi.</p>
          <div className="documents-filtres">
            <label>
              Période{' '}
              <select
                aria-label="Période du bilan"
                value={bilanPeriode}
                onChange={(e) => { setBilanPeriode(e.target.value); setBilanResultat(null) }}
              >
                <option value="mois">Mois</option>
                <option value="trimestre">Trimestre</option>
                <option value="annee">Année</option>
                <option value="dates">Deux dates</option>
              </select>
            </label>
            {(bilanPeriode === 'mois' || bilanPeriode === 'trimestre') && (
              <label>
                {bilanPeriode === 'mois' ? 'Mois choisi' : 'Un mois du trimestre'}{' '}
                <input type="month" aria-label="Mois du bilan"
                  value={bilanMois}
                  onChange={(e) => setBilanMois(e.target.value)} />
              </label>
            )}
            {bilanPeriode === 'dates' && (
              <>
                <label>
                  Du{' '}
                  <input type="date" aria-label="Début du bilan"
                    value={bilanDebut}
                    onChange={(e) => setBilanDebut(e.target.value)} />
                </label>
                <label>
                  Au{' '}
                  <input type="date" aria-label="Fin du bilan"
                    value={bilanFin}
                    onChange={(e) => setBilanFin(e.target.value)} />
                </label>
              </>
            )}
            <button type="button" className="documents-bouton principal"
              disabled={occupe
                || (bilanPeriode === 'dates' && (!bilanDebut || !bilanFin))
                || ((bilanPeriode === 'mois' || bilanPeriode === 'trimestre')
                  && !bilanMois)}
              onClick={() => void genererBilan(false)}>
              Générer le bilan
            </button>
            {bilanResultat?.existe && (
              <button type="button" className="documents-bouton"
                disabled={occupe} onClick={() => void genererBilan(true)}>
                Remplacer l'ancien
              </button>
            )}
          </div>
          {bilanResultat && !bilanResultat.existe && (
            <>
              <p role="status">
                Bilan {bilanResultat.periode} :{' '}
                {bilanResultat.resume?.par_statut?.['Terminé'] ?? 0} terminé(s),{' '}
                {bilanResultat.resume?.par_statut?.['En cours'] ?? 0} en cours,{' '}
                {bilanResultat.resume?.par_statut?.['Bloqué'] ?? 0} bloqué(s) —{' '}
                généré {formaterMontant(bilanResultat.resume?.montant_genere ?? 0)} F CFA,
                à venir {formaterMontant(bilanResultat.resume?.montant_a_venir ?? 0)} F CFA.
              </p>
              <div className="documents-actions">
                {bilanResultat.fichiers?.pdf?.id && surLireDocument && (
                  <button type="button" className="documents-bouton"
                    onClick={() => surLireDocument({
                      id: bilanResultat.fichiers.pdf.id,
                      nom: bilanResultat.fichiers.pdf.nom,
                      taille: bilanResultat.fichiers.pdf.taille,
                      chemin: bilanResultat.fichiers.pdf.chemin,
                    })}>
                    Lire le PDF
                  </button>
                )}
                {bilanResultat.fichiers?.word?.id && surOuvrirAvec && (
                  <button type="button" className="documents-bouton"
                    onClick={() => surOuvrirAvec({
                      id: bilanResultat.fichiers.word.id,
                      nom: bilanResultat.fichiers.word.nom,
                      taille: bilanResultat.fichiers.word.taille,
                      chemin: bilanResultat.fichiers.word.chemin,
                    })}>
                    Ouvrir le Word
                  </button>
                )}
              </div>
              {bilanResultat.html && (
                <iframe
                  title="Aperçu du bilan"
                  sandbox=""
                  srcDoc={bilanResultat.html}
                  style={{ width: '100%', height: 520, border: 0,
                    background: '#fff' }}
                />
              )}
            </>
          )}
        </div>
      )}
      {exportExiste && (
        <div className="documents-proposition" role="alertdialog" aria-label="Export existant">
          <p>
            L'export {annee} existe déjà ({exportExiste.join(', ')}). Le remplacer ?
          </p>
          <button type="button" className="documents-bouton" onClick={() => void exporter(true)}>
            Remplacer
          </button>
          <button type="button" className="documents-bouton" onClick={() => setExportExiste(null)}>
            Garder l'ancien
          </button>
        </div>
      )}
      {proposition && (
        <div className="documents-proposition" role="alertdialog" aria-label="Ligne de suivi proposée par SAM">
          <p>
            <strong>SAM propose d'ajouter au suivi :</strong>{' '}
            {proposition.date} — {proposition.client} — {proposition.travail} —{' '}
            {proposition.statut}
            {typeof proposition.montant === 'number'
              ? ` — ${formaterMontant(proposition.montant)} F CFA`
              : ''}
          </p>
          <div className="documents-actions">
          <button
            type="button"
            className="documents-bouton"
            onClick={async () => {
              if (await enregistrerLigne('travaux', proposition)) {
                surPropositionTraitee?.()
              }
            }}
          >
            Accepter
          </button>
          <button
            type="button"
            className="documents-bouton"
            onClick={() => {
              setEdition({ genre: 'travaux', ligne: { ...proposition } })
              setVue('travaux')
              surPropositionTraitee?.()
            }}
          >
            Corriger
          </button>
          <button
            type="button"
            className="documents-bouton"
            onClick={() => surPropositionTraitee?.()}
          >
            Refuser
          </button>
          </div>
        </div>
      )}
      {apercuImport && (
        <div className="documents-proposition" role="alertdialog" aria-label="Aperçu de l'import">
          <p>
            <strong>Aperçu de l'import :</strong>{' '}
            {apercuImport.comptes?.travaux ?? 0} travaux,{' '}
            {apercuImport.comptes?.formations ?? 0} formations,{' '}
            {apercuImport.comptes?.certifications ?? 0} certifications.
            Les doublons seront mis à jour, pas répétés.
          </p>
          {(apercuImport.erreurs ?? []).map((e: string) => (
            <p key={e} className="documents-alerte">
              {e}
            </p>
          ))}
          <button type="button" className="documents-bouton" disabled={occupe} onClick={() => void accepterImport()}>
            Accepter l'import
          </button>
          <button type="button" className="documents-bouton" onClick={() => setApercuImport(null)}>
            Refuser
          </button>
        </div>
      )}

      {edition && (
        <form
          className="suivi-edition"
          onSubmit={(e) => {
            e.preventDefault()
            void enregistrerLigne(edition.genre, edition.ligne)
          }}
        >
          {COLONNES[edition.genre].map((c) => (
            <label key={c.cle} className="documents-champ">
              <span>{c.libelle}</span>
              {champEdition(edition.genre, c)}
            </label>
          ))}
          <div className="documents-actions">
            <button type="submit" className="documents-bouton principal" disabled={occupe}>
              Enregistrer
            </button>
            <button type="button" className="documents-bouton" onClick={() => setEdition(null)}>
              Annuler
            </button>
          </div>
        </form>
      )}

      {vue !== 'resume' && tableau(vue)}
      {vue === 'resume' && (
        <div className="suivi-resume">
          <div className="suivi-cartes">
            {Object.entries(resume.par_statut ?? {}).map(([statut, nombre]) => (
              <div key={statut} className="suivi-carte">
                <strong>{String(nombre)}</strong>
                <span>Travaux — {statut}</span>
              </div>
            ))}
            <div className="suivi-carte">
              <strong>
                {resume.taux_reussite === null || resume.taux_reussite === undefined
                  ? '—'
                  : `${resume.taux_reussite} %`}
              </strong>
              <span>Taux de réussite</span>
            </div>
            <div className="suivi-carte">
              <strong>{formaterMontant(resume.montant_genere ?? 0)} F CFA</strong>
              <span>Montant généré (terminés)</span>
            </div>
            <div className="suivi-carte">
              <strong>{formaterMontant(resume.montant_a_venir ?? 0)} F CFA</strong>
              <span>Montant à venir</span>
            </div>
            <div className="suivi-carte">
              <strong>{resume.formations ?? 0}</strong>
              <span>Formations ({resume.heures_formation ?? 0} h)</span>
            </div>
            <div className="suivi-carte">
              <strong>{resume.certifications ?? 0}</strong>
              <span>
                Certifications
                {resume.certifications_expirees
                  ? ` — ${resume.certifications_expirees} expirée(s)`
                  : ''}
                {resume.certifications_bientot
                  ? ` — ${resume.certifications_bientot} expire(nt) bientôt`
                  : ''}
              </span>
            </div>
          </div>
          <h4>Bilan par mois</h4>
          <table className="suivi-tableau">
            <thead>
              <tr>
                <th>Mois</th>
                <th>Travaux</th>
                <th>Généré</th>
              </tr>
            </thead>
            <tbody>
              {(resume.par_mois ?? []).map((m: any) => (
                <tr key={m.mois}>
                  <td>{m.mois}</td>
                  <td>{m.nombre}</td>
                  <td>{formaterMontant(m.genere)} F CFA</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h4>Bilan par client</h4>
          <table className="suivi-tableau">
            <thead>
              <tr>
                <th>Client</th>
                <th>Travaux</th>
                <th>Généré</th>
                <th>À venir</th>
              </tr>
            </thead>
            <tbody>
              {(resume.par_client ?? []).map((b: any) => (
                <tr key={b.client}>
                  <td>{b.client}</td>
                  <td>{b.nombre}</td>
                  <td>{formaterMontant(b.genere)} F CFA</td>
                  <td>{formaterMontant(b.a_venir)} F CFA</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
