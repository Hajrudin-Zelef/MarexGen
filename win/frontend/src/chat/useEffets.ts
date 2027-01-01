import { fusionnerRappels, lireRappels } from '../rappels'
import { app } from '../wails'
import { useEffect, useRef } from 'react'
import { lireBinding, sessionMemorisee } from './outils'
import type { useTour } from './useTour'
import type { usePages } from './usePages'
import type { useEtats } from './useEtats'

export function useEffets(p: ReturnType<typeof useTour> & ReturnType<typeof usePages> & ReturnType<typeof useEtats> & { reprise: boolean | undefined }) {
  const { actionUtilisateur, actuEtatRef, appliquerParametres, ecritureParametres, lectureInitiale,
  modulesEteintsRef, montrerAlertes, ouvrirSession, panneau, panneauRef, parametres, rafraichirSessions,
  reprise, setActuEnAttente, setActuEtat, setBulleSysteme, setMonpcEtat, setPartage, setRaccourci,
  setRappelsDus, setRetardsAgenda, setStatutDictee, setVlcDispo } = p
  useEffect(() => {
    // fetch initial : synchronisation avec le pont (système externe)
    void rafraichirSessions() // oxlint-disable-line react/set-state-in-effect
    app.ListerModeles()
    app.ListerCompetences()
    app.ListerNavigateurs()
    app.BrowseStatut()
    app.ListerTaches() // lot 9 : évite de reproposer une tâche déjà ouverte
    app.ListerRappels() // point 12 : pastille Agenda dès l'ouverture
    // Lot 12 : rappels manqués pendant que l'app était fermée (une seule fois).
    lireBinding(() => app.RappelsManques())
      .then((manques) => setRappelsDus((avant) => fusionnerRappels(avant, lireRappels(manques))))
      .catch(() => {})
    // Lot 18-4 A : retards, et alertes parties avant l'écran.
    lireBinding(() => app.AgendaEtat())
      .then((etat) => {
        setRetardsAgenda(Number(etat?.retards) || 0)
        montrerAlertes(etat?.alertes)
      })
      .catch(() => {})
    // Lot 17 : pastille des actualités dès l'ouverture (cache disque).
    lireBinding(() => app.ActualitesEtat())
      .then((etat) => {
        if (etat) {
          actuEtatRef.current = etat
          setActuEtat(etat)
        }
      })
      .catch(() => undefined)
    app.StatutPartage().then(setPartage).catch(() => {
      setPartage({ disponible: false, actif: false })
    })
    app.StatutDictee().then(setStatutDictee).catch(() => {
      setStatutDictee({ disponible: false })
    })
    // Lot 14k : VLC installé ? (bouton « Lire dans VLC » absent sinon).
    lireBinding(() => app.VlcDisponible())
      .then((dispo) => setVlcDispo(Boolean(dispo)))
      .catch(() => setVlcDispo(false))
    // Reprise après actualisation UNIQUEMENT (témoin reprise d'App) : la
    // session mémorisée est rouverte sans ressaisie (id inconnu → erreur
    // pont, sans crash). Un login frais atterrit sur l'accueil.
    const memorisee = sessionMemorisee()
    if (reprise && memorisee) ouvrirSession(memorisee)
  }, [rafraichirSessions, ouvrirSession, reprise])

  // réglages persistés : lus une fois au montage, appliqués avant les
  // interactions (thème/palette + bascules web/permission pré-remplies).
  useEffect(() => {
    let vivant = true
    void app
      .ParametresLire()
      .then((p) => {
        // Donnée potentiellement périmée : un événement pont:ok {parametres}
        // déjà reçu (lectureInitiale=false) ou une action utilisateur priment.
        if (vivant && p && lectureInitiale.current && !actionUtilisateur.current) {
          appliquerParametres(p)
        }
        lectureInitiale.current = false
      })
      .catch(() => {
        lectureInitiale.current = false
      })
    return () => {
      vivant = false
    }
  }, [appliquerParametres])

  useEffect(() => {
    panneauRef.current = panneau
  }, [panneau])

  // ouverture d'un panneau → son listing est demandé (réponse via pont:ok).
  // Le panneau Paramètres charge competences + depenses + coffre d'un coup :
  // chaque section affiche son contenu dès qu'on clique dessus.
  useEffect(() => {
    if (panneau === 'memoire') app.ListerMemoire()
    else if (panneau === 'contexte') app.ContexteInfo()
    else if (panneau === 'taches') app.ListerTaches()
    else if (panneau === 'corpus') app.CorpusStatut()
    else if (panneau === 'rappels') {
      app.ListerRappels()
      lireBinding(() => app.Raccourci())
        .then((r) => setRaccourci({ valeur: r?.valeur ?? '', erreur: r?.erreur ?? '' }))
        .catch(() => setRaccourci({ valeur: '', erreur: 'raccourci indisponible' }))
    }
    else if (panneau === 'actualites') {
      // Affichage immédiat du cache, pastille remise à zéro.
      lireBinding(() => app.ActualitesEtat())
        .then((etat) => {
          if (etat) {
            actuEtatRef.current = { ...etat, nouveautes: 0 }
            setActuEtat({ ...etat, nouveautes: 0 })
            setActuEnAttente(null)
          }
        })
        .catch(() => undefined)
      void app.ActualitesMarquerVues().catch(() => undefined)
    }
    else if (panneau === 'monpc' || (panneau === 'vitrine' && !modulesEteintsRef.current.includes('monpc'))) {
      lireBinding(() => app.MonPCEtat())
        .then((etat) => {
          if (etat) setMonpcEtat(etat)
        })
        .catch(() => undefined)
    }
    else if (panneau === 'parametres') {
      app.ListerCompetences()
      app.ListerDepenses()
      app.CoffreStatut()
    }
  }, [panneau])

  // Lot 14n-bis : raccourci « Parler à SAM » refusé au démarrage, dit une fois.
  const raccourciParlerVerifie = useRef(false)
  useEffect(() => {
    if (raccourciParlerVerifie.current) return
    raccourciParlerVerifie.current = true
    lireBinding(() => app.RaccourciParler())
      .then((r) => {
        if (r?.erreur) {
          setBulleSysteme(
            `Le raccourci ${r.valeur || 'Ctrl+Maj+F9'} est déjà pris par une autre application. ` +
            'Choisis-en un autre dans Paramètres > Voix.')
        }
      })
      .catch(() => undefined)
  }, [])

  // Lot 14 : dossier et taille réels du cache, relus à chaque changement (le
  // pont peut refuser un dossier : l'écran montre alors celui resté actif).
  const dossierCache = parametres?.cache_dossier
  useEffect(() => {
    if (panneau !== 'parametres') return
    // Après l'écriture du réglage en cours, sinon on lirait l'ancien dossier.
    ecritureParametres.current = ecritureParametres.current
      .then(() => app.CacheStatut())
      .catch(() => undefined)
  }, [panneau, dossierCache])

  return { dossierCache, raccourciParlerVerifie }
}
