// Lot 16E « Gardien du PC » : bloc en haut de Mon PC et carte montrée
// par SAM dans le chat. Même carte de panne, même bouton « Appliquer »
// dans les deux cas : la réparation ne part que sur un clic humain,
// l'écran n'envoie à Go que l'identifiant de la panne et celui de la
// réparation (catalogue fermé côté Go). Le titre, la cause et
// l'action affichés viennent toujours de Go, jamais du texte de SAM.
import { useEffect, useId, useRef, useState } from 'react'
import { app, souscrire } from '../wails'
import { panneMontree, panneVisee, surPanneVisee } from '../gardien-cible'
import {
  LIBELLES_PAGES,
  dureeReparationLisible,
  heureReleve,
  jourHeureLisible,
  jourLisible,
  libelleAdminGardien,
  libelleDomaineGardien,
  libelleGravite,
  libelleRetourArriere,
  normaliserEtatGardien,
  trierPannes,
} from '../monpc'
import type {
  EtatGardien,
  PanneGardien,
  ReparationGardien,
  ResultatGardien,
} from '../monpc'
import './gardien.css'

// Abonnement partagé à « gardien:maj » : le bloc Mon PC et chaque
// carte de SAM écoutent le même événement, or EventsOff de Wails
// retire TOUS les écouteurs d'un nom — un seul abonnement réel,
// redistribué ici, retiré quand plus personne n'écoute.
const ecouteursGardien = new Set<() => void>()
let desabonnerGardien: (() => void) | null = null

function abonnerGardien(cb: () => void): () => void {
  ecouteursGardien.add(cb)
  if (!desabonnerGardien) {
    try {
      const retour = souscrire('gardien:maj', () => {
        for (const ecouteur of [...ecouteursGardien]) ecouteur()
      })
      desabonnerGardien = typeof retour === 'function' ? retour : () => undefined
    } catch {
      // Hors application de bureau : pas d'événements, l'état relu à
      // l'arrivée sur l'écran suffit.
      desabonnerGardien = () => undefined
    }
  }
  return () => {
    ecouteursGardien.delete(cb)
    if (ecouteursGardien.size === 0 && desabonnerGardien) {
      desabonnerGardien()
      desabonnerGardien = null
    }
  }
}

interface CartePanneProps {
  panne: PanneGardien
  // Une réparation est déjà en cours (ou coffre verrouillé) : tous les
  // « Appliquer » sont désactivés, une seule réparation à la fois.
  bloque?: boolean
  raisonBloque?: string
  // Mon PC affiche le résultat au-dessus de la liste (la panne peut
  // disparaître de l'état relu) ; la carte de SAM l'affiche en place.
  afficherResultatLocal?: boolean
  surAppliquer: (panne: PanneGardien, reparation: ReparationGardien) => Promise<ResultatGardien>
  surOuvrirPage: (cle: string) => void
}

export function CartePanneGardien({
  panne,
  bloque = false,
  raisonBloque,
  afficherResultatLocal = true,
  surAppliquer,
  surOuvrirPage,
}: CartePanneProps) {
  const [confirmation, setConfirmation] = useState(false)
  const [enCours, setEnCours] = useState(false)
  const [resultat, setResultat] = useState<ResultatGardien | null>(null)
  const idTitre = useId()
  const idConfirmation = useId()
  const boutonRetour = useRef<HTMLButtonElement | null>(null)
  const reparation = panne.reparation

  // Confirmation ouverte : le focus va sur « Retour » (le choix sûr),
  // jamais sur « Confirmer » — un second Entrée ne doit pas valider.
  useEffect(() => {
    if (confirmation) boutonRetour.current?.focus({ preventScroll: true })
  }, [confirmation])

  async function appliquer() {
    if (!reparation || bloque || enCours) return
    setConfirmation(false)
    setEnCours(true)
    setResultat(null)
    try {
      const r = await surAppliquer(panne, reparation)
      if (afficherResultatLocal) setResultat(r)
    } catch {
      if (afficherResultatLocal) {
        setResultat({
          resultat: 'Rien fait',
          message: "L'application ne répond pas : rien n'a été lancé.",
          etat: normaliserEtatGardien(null),
        })
      }
    } finally {
      setEnCours(false)
    }
  }

  function clicAppliquer() {
    if (!reparation || bloque || enCours) return
    // Deuxième confirmation seulement si l'action ne peut pas être
    // annulée (reparation.confirmation, décidé par Go).
    if (reparation.confirmation) setConfirmation(true)
    else void appliquer()
  }

  return (
    <article
      className={`gardien-panne gravite-${panne.gravite}`}
      aria-labelledby={idTitre}
      data-panne={panne.id}
      tabIndex={-1}
    >
      <p className="gardien-panne-entete">
        <span className={`gardien-gravite gravite-${panne.gravite}`}>
          {libelleGravite(panne.gravite)}
        </span>
        <span className="gardien-domaine">{libelleDomaineGardien(panne.domaine)}</span>
      </p>
      <h3 id={idTitre} className="gardien-panne-titre">{panne.titre}</h3>
      <p className="gardien-cause">
        {panne.certitude === 'sûre' ? 'Cause (sûre) : ' : 'Cause probable : '}
        {panne.cause}
      </p>
      {panne.preuve && (
        <details className="gardien-preuve">
          <summary>Preuve</summary>
          <p>{panne.preuve}</p>
        </details>
      )}
      {panne.solution && (
        <p className="gardien-solution">
          <strong>Solution : </strong>
          {panne.solution}
        </p>
      )}

      {reparation && (
        <div className="gardien-reparation">
          <p className="gardien-reparation-quoi">
            <strong>Ce que fera « Appliquer » : </strong>
            {reparation.description}
          </p>
          <ul className="gardien-reparation-meta">
            <li>Durée : {dureeReparationLisible(reparation.dureeSecondes)}</li>
            <li>{libelleAdminGardien(reparation)}</li>
            {reparation.redemarrage && (
              <li>Un redémarrage du PC sera nécessaire ensuite (jamais sans te le demander)</li>
            )}
            <li className={reparation.retourArriere === 'non' ? 'gardien-sans-retour' : undefined}>
              {libelleRetourArriere(reparation.retourArriere)}
            </li>
          </ul>
        </div>
      )}

      {resultat && (
        <p className="gardien-resultat" role="status">
          <strong>{resultat.resultat}</strong>
          {resultat.message ? ` — ${resultat.message}` : ''}
        </p>
      )}
      {enCours && (
        <p className="gardien-en-cours" role="status">
          Réparation en cours… l'état réel sera relu avant de conclure.
        </p>
      )}
      {bloque && reparation && !enCours && (
        <p className="gardien-note">
          {raisonBloque ?? 'Une réparation est déjà en cours : attends sa fin.'}
        </p>
      )}

      {confirmation && reparation ? (
        <div
          className="gardien-confirmation"
          role="alertdialog"
          aria-labelledby={idConfirmation}
          onKeyDown={(e) => {
            if (e.key === 'Escape') setConfirmation(false)
          }}
        >
          <p id={idConfirmation}>
            <strong>Cette action ne peut pas être annulée.</strong>{' '}
            {reparation.description} {libelleRetourArriere(reparation.retourArriere)}.
          </p>
          <div className="gardien-actions">
            <button
              type="button"
              className="gardien-bouton gardien-bouton-appliquer"
              disabled={bloque || enCours}
              onClick={() => void appliquer()}
            >
              Confirmer et appliquer
            </button>
            <button
              type="button"
              ref={boutonRetour}
              className="gardien-bouton"
              onClick={() => setConfirmation(false)}
            >
              Retour
            </button>
          </div>
        </div>
      ) : (
        <div className="gardien-actions">
          {reparation && (
            <button
              type="button"
              className="gardien-bouton gardien-bouton-appliquer"
              disabled={bloque || enCours}
              aria-label={`Appliquer la réparation : ${panne.titre}`}
              onClick={clicAppliquer}
            >
              {enCours ? 'Réparation en cours…' : 'Appliquer'}
            </button>
          )}
          {panne.pageWindows && (
            <button
              type="button"
              className="gardien-bouton"
              onClick={() => surOuvrirPage(panne.pageWindows as string)}
            >
              {LIBELLES_PAGES[panne.pageWindows] ?? 'Ouvrir la page Windows'}
            </button>
          )}
        </div>
      )}
    </article>
  )
}

// ── Bloc « Gardien » en haut de Mon PC ────────────────────────────
// L'état vient de Go : relu à l'arrivée sur l'écran, au retour après
// fermeture pendant une réparation, et à chaque événement
// « gardien:maj ». Rien n'est gardé d'une visite à l'autre.
export function BlocGardien({ visible = true }: { visible?: boolean }) {
  const [etat, setEtat] = useState<EtatGardien | null>(null)
  const [recherche, setRecherche] = useState(false)
  const [resultat, setResultat] = useState<ResultatGardien | null>(null)
  const [avis, setAvis] = useState<string | null>(null)
  const [annulation, setAnnulation] = useState<string | null>(null)
  const dejaVisible = useRef(visible)
  const bloc = useRef<HTMLElement | null>(null)
  const [visee, setVisee] = useState(0)

  // Clic sur une bulle : la panne visée vient à l'écran avec le focus.
  useEffect(() => surPanneVisee(() => setVisee((n) => n + 1)), [])
  useEffect(() => {
    const id = panneVisee()
    if (!visible || !id || !etat) return
    const carte = [...(bloc.current?.querySelectorAll<HTMLElement>('[data-panne]') ?? [])]
      .find((e) => e.dataset.panne === id)
    panneMontree()
    carte?.scrollIntoView?.({ block: 'center' })
    carte?.focus({ preventScroll: true })
  }, [visible, etat, visee])

  function relire() {
    app
      .GardienEtat()
      .then((e) => setEtat(normaliserEtatGardien(e)))
      .catch(() => setAvis("État du Gardien illisible pour le moment."))
  }

  useEffect(() => {
    let vivant = true
    app
      .GardienEtat()
      .then((e) => {
        if (vivant) setEtat(normaliserEtatGardien(e))
      })
      .catch(() => {
        if (vivant) setAvis("État du Gardien illisible pour le moment.")
      })
    const desabonner = abonnerGardien(() => {
      if (vivant) relire()
    })
    return () => {
      vivant = false
      desabonner()
    }
    // relire est stable en pratique (bindings lus à chaque appel).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Retour sur l'écran (fermé pendant une réparation) : état relu.
  useEffect(() => {
    if (visible && !dejaVisible.current) relire()
    dejaVisible.current = visible
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible])

  function chercher() {
    if (recherche || etat?.enCours || etat?.verrouille) return
    setAvis(null)
    setResultat(null)
    setRecherche(true)
    app
      .GardienChercher()
      .then((e) => setEtat(normaliserEtatGardien(e)))
      .catch(() => setAvis('Recherche des pannes impossible pour le moment.'))
      .finally(() => setRecherche(false))
  }

  async function appliquer(
    panne: PanneGardien,
    reparation: ReparationGardien,
  ): Promise<ResultatGardien> {
    setAvis(null)
    const r = await app.GardienAppliquer(panne.id, reparation.id)
    const propre: ResultatGardien = {
      resultat: r?.resultat ?? 'Rien fait',
      message: r?.message ?? '',
      etat: normaliserEtatGardien(r?.etat),
    }
    setEtat(propre.etat)
    setResultat(propre)
    return propre
  }

  function annuler(panneId: string) {
    if (annulation) return
    setAvis(null)
    setAnnulation(panneId)
    app
      .GardienAnnuler(panneId)
      .then((r) => {
        const propre: ResultatGardien = {
          resultat: r?.resultat ?? 'Rien fait',
          message: r?.message ?? '',
          etat: normaliserEtatGardien(r?.etat),
        }
        setEtat(propre.etat)
        setResultat(propre)
      })
      .catch(() => setAvis("Retour en arrière impossible : l'application ne répond pas."))
      .finally(() => setAnnulation(null))
  }

  function ouvrirPage(cle: string) {
    setAvis(null)
    app
      .MonPCOuvrirPageWindows(cle)
      .then((r) => {
        if (r?.erreur) setAvis(`Page Windows indisponible : ${r.erreur}`)
      })
      .catch(() => setAvis('Page Windows indisponible.'))
  }

  const diagnostic = etat ? heureReleve(etat.diagnosticLe) : null
  const enDiagnostic = recherche || Boolean(etat?.enCours)
  const reparationEnCours = etat?.reparationEnCours
  const pannes = etat ? trierPannes(etat.pannes) : []
  const pause = etat?.pauseMaj

  return (
    <section ref={bloc} className="gardien-bloc" aria-label="Gardien du PC">
      <div className="gardien-bloc-entete">
        <h2>Gardien du PC</h2>
        <button
          type="button"
          className="gardien-bouton"
          disabled={enDiagnostic || Boolean(etat?.verrouille) || !etat}
          onClick={chercher}
        >
          {enDiagnostic ? 'Recherche en cours…' : 'Chercher les pannes'}
        </button>
      </div>
      <p className="gardien-note">
        Le Gardien trouve ce qui ne va pas et montre la preuve. Rien n'est
        changé sur ton PC sans ton clic sur « Appliquer ».
        {diagnostic ? ` Dernier diagnostic à ${diagnostic}.` : ''}
      </p>

      {avis && (
        <p className="gardien-avis" role="status">{avis}</p>
      )}
      {resultat && (
        <p className="gardien-resultat" role="status">
          <strong>{resultat.resultat}</strong>
          {resultat.message ? ` — ${resultat.message}` : ''}
        </p>
      )}

      {!etat ? (
        <p className="gardien-note" role="status">Lecture de l'état du Gardien…</p>
      ) : etat.verrouille ? (
        <p className="gardien-note">
          Coffre verrouillé : déverrouille l'application pour voir les pannes
          et réparer.
        </p>
      ) : (
        <>
          {reparationEnCours && (
            <p className="gardien-en-cours" role="status">
              Réparation en cours : {reparationEnCours.titre}… Tu peux fermer
              cet écran, l'état sera juste au retour.
            </p>
          )}

          {pannes.length === 0 ? (
            <p className="gardien-aucune">
              {enDiagnostic
                ? 'Recherche des pannes en cours…'
                : etat.diagnosticLe
                  ? 'Aucune panne trouvée au dernier diagnostic.'
                  : 'Pas encore de diagnostic : clique sur « Chercher les pannes ».'}
            </p>
          ) : (
            <div className="gardien-pannes">
              {pannes.map((panne) => (
                <CartePanneGardien
                  key={panne.id}
                  panne={panne}
                  bloque={Boolean(reparationEnCours)}
                  afficherResultatLocal={false}
                  surAppliquer={appliquer}
                  surOuvrirPage={ouvrirPage}
                />
              ))}
            </div>
          )}

          {etat.inconnus.length > 0 && (
            <ul className="gardien-inconnus">
              {etat.inconnus.map((inconnu, i) => (
                <li key={`${inconnu}-${i}`}>
                  {/pas pu vérifier/i.test(inconnu) ? inconnu : `Pas pu vérifier : ${inconnu}`}
                </li>
              ))}
            </ul>
          )}

          {pause && (
            <div className="gardien-pause">
              <h3>Mises à jour Windows</h3>
              {pause.gereEntreprise ? (
                <p>
                  {pause.phrase ??
                    'Les mises à jour de ce PC sont gérées par ton entreprise : la pause se règle avec elle.'}
                </p>
              ) : !pause.connue ? (
                <p>{pause.phrase ?? 'Pas pu vérifier si les mises à jour sont en pause.'}</p>
              ) : pause.phrase ? (
                <p>{pause.phrase}</p>
              ) : pause.active ? (
                <p>
                  Mises à jour en pause
                  {jourLisible(pause.fin) ? ` jusqu'au ${jourLisible(pause.fin)}` : ''}.{' '}
                  Pendant la pause, les corrections de sécurité attendent aussi.
                </p>
              ) : (
                <p>Aucune pause des mises à jour en cours.</p>
              )}
              <div className="gardien-actions">
                <button
                  type="button"
                  className="gardien-bouton"
                  onClick={() => ouvrirPage('windows-update')}
                >
                  Choisir une date
                </button>
              </div>
            </div>
          )}

          {etat.dernieresReparations.length > 0 && (
            <div className="gardien-dernieres">
              <h3>Dernières réparations</h3>
              <ul className="gardien-dernieres-liste">
                {etat.dernieresReparations.map((r, i) => (
                  <li key={`${r.date}-${r.panneId}-${i}`}>
                    <span className="gardien-derniere-texte">
                      <span>{r.titre}</span>
                      <span className="gardien-derniere-meta">
                        {jourHeureLisible(r.date) ? ` — ${jourHeureLisible(r.date)}` : ''}
                        {' · '}{r.resultat}
                      </span>
                    </span>
                    {r.annulable && (
                      <button
                        type="button"
                        className="gardien-bouton"
                        disabled={Boolean(reparationEnCours) || annulation !== null}
                        aria-label={`Annuler la réparation : ${r.titre}`}
                        onClick={() => annuler(r.panneId)}
                      >
                        {annulation === r.panneId ? 'Annulation en cours…' : 'Annuler'}
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </section>
  )
}

// ── Carte de SAM : :::carte {"type":"gardien","panne":"<id>"} ::: ──
// Lit la vraie panne auprès de Go (GardienPanne) : le texte de SAM ne
// remplace jamais le titre, la cause ni l'action affichés. SAM ne
// peut pas appliquer — seul le clic humain sur « Appliquer » le peut.
export function CarteGardienSAM({ panneId }: { panneId: string }) {
  const [panne, setPanne] = useState<PanneGardien | null>(null)
  const [etat, setEtat] = useState<EtatGardien | null>(null)
  const [chargee, setChargee] = useState(false)
  const [avis, setAvis] = useState<string | null>(null)
  // Après un clic « Appliquer », le résultat affiché reste : un
  // événement « gardien:maj » ne doit pas le remplacer par
  // « cette panne n'est plus là ».
  const resultatAffiche = useRef(false)

  useEffect(() => {
    let vivant = true
    const relire = () => {
      app
        .GardienPanne(panneId)
        .then((r) => {
          if (!vivant || resultatAffiche.current) return
          setEtat(normaliserEtatGardien(r?.etat))
          setPanne(r?.trouvee && r?.panne ? r.panne : null)
          setChargee(true)
        })
        .catch(() => {
          if (!vivant || resultatAffiche.current) return
          setPanne(null)
          setChargee(true)
        })
    }
    relire()
    const desabonner = abonnerGardien(relire)
    return () => {
      vivant = false
      desabonner()
    }
  }, [panneId])

  async function appliquer(
    p: PanneGardien,
    reparation: ReparationGardien,
  ): Promise<ResultatGardien> {
    const r = await app.GardienAppliquer(p.id, reparation.id)
    const propre: ResultatGardien = {
      resultat: r?.resultat ?? 'Rien fait',
      message: r?.message ?? '',
      etat: normaliserEtatGardien(r?.etat),
    }
    resultatAffiche.current = true
    setEtat(propre.etat)
    // Panne toujours là après relecture : carte fraîche de Go.
    const fraiche = propre.etat.pannes.find((x) => x.id === p.id)
    if (fraiche) setPanne(fraiche)
    return propre
  }

  function ouvrirPage(cle: string) {
    setAvis(null)
    app
      .MonPCOuvrirPageWindows(cle)
      .then((r) => {
        if (r?.erreur) setAvis(`Page Windows indisponible : ${r.erreur}`)
      })
      .catch(() => setAvis('Page Windows indisponible.'))
  }

  if (!chargee) {
    return (
      <div className="carte gardien-carte-sam">
        <p className="gardien-note" role="status">Lecture de la panne…</p>
      </div>
    )
  }
  if (etat?.verrouille) {
    return (
      <div className="carte gardien-carte-sam">
        <p className="gardien-note">
          Coffre verrouillé : déverrouille l'application pour voir cette panne.
        </p>
      </div>
    )
  }
  if (!panne) {
    return (
      <div className="carte gardien-carte-sam">
        <p>Cette panne n'est plus là. Elle a peut-être déjà été réparée.</p>
      </div>
    )
  }
  return (
    <div className="carte gardien-carte-sam">
      {avis && (
        <p className="gardien-avis" role="status">{avis}</p>
      )}
      <CartePanneGardien
        panne={panne}
        bloque={Boolean(etat?.reparationEnCours)}
        surAppliquer={appliquer}
        surOuvrirPage={ouvrirPage}
      />
    </div>
  )
}
