import { lireContenus } from '../contenus'
import { arreterTousMedias } from '../media'
import { type ResultatDictee } from '../parametres'
import { ajouterFichiers, type Fichier } from '../pieces'
import { lireSamagent, lireMode, etatReflexion, modeleDeLAlias, type Samagent } from '../samagent'
import { arreter as arreterVoix, lire as lireVoix } from '../voix'
import { type InfoFichier, app } from '../wails'
import { useCallback, useEffect } from 'react'
import { memoriserSession, type DepotFichiers } from './outils'
import type { useTour } from './useTour'
import type { usePages } from './usePages'
import type { useEtats } from './useEtats'

export function useFichiers(p: ReturnType<typeof useTour> & ReturnType<typeof usePages> & ReturnType<typeof useEtats> & { depot: DepotFichiers | null }) {
  const { changerParametre, depot, dicteeEnCours, directMasque, enTour, erreurTourRef,
  memoriserFichiersConnus, modeRef, modeles, numeroDiscussion, ouvrirVolet, panneauRef, parametres,
  reactionsRef, reglagesOuverts, sessionActive, sessions, setApercu, setAutorisation, setAvisSaisie,
  setBulleSysteme, setClasseurVersion, setCollage, setColonneRaisonnement, setCompactage, setDebutDictee,
  setDicteeEnCours, setDirect, setErreurDictee, setErreurVoix, setFicheClasseurDemandee, setFichiers,
  setLectureAuto, setLimiteClasseur, setMetas, setNotesClasseur, setRaisonnements, setReactions,
  setSuiteProposee, setSuppression, setTexteSaisi, suppression } = p
  // ── lot 10 : fichiers joints et presse-papiers ──
  const joindre = useCallback((infos: InfoFichier[]) => {
    const bons = infos.filter((i) => !i.erreur && i.chemin)
    const refus = infos.filter((i) => i.erreur)
    if (bons.length > 0) {
      const ajoutes = bons.map((i) => ({
        nom: i.nom, taille: i.taille, chemin: i.chemin, dossier: i.dossier,
        id: i.id, executable: i.executable,
      }))
      memoriserFichiersConnus(ajoutes)
      setFichiers((avant) => ajouterFichiers(avant, ajoutes))
    }
    setAvisSaisie(refus.length > 0 ? refus.map((i) => `« ${i.nom} » : ${i.erreur}`).join(' · ') : null)
  }, [memoriserFichiersConnus])

  const choisirFichiers = useCallback(() => {
    void app
      .ChoisirFichiers()
      .then(joindre)
      .catch((e: unknown) => setAvisSaisie(e instanceof Error ? e.message : 'sélecteur de fichiers indisponible'))
  }, [joindre])

  const analyserPressePapiers = useCallback((consigne: string) => {
    setAvisSaisie(null)
    void app
      .LirePressePapiers()
      .then((r) => {
        if (r.erreur) {
          setAvisSaisie(r.erreur)
          return
        }
        if (r.genre === 'texte' && r.texte) {
          setCollage({ texte: r.texte, tronque: Boolean(r.tronque) })
        } else if (r.genre === 'image' && r.fichier) {
          const capture: Fichier = {
            nom: r.nom ?? 'capture.png', taille: r.taille ?? 0, chemin: r.fichier, id: r.id,
          }
          memoriserFichiersConnus([capture])
          setFichiers((avant) => ajouterFichiers(avant, [capture]))
        } else {
          setAvisSaisie('Le presse-papiers est vide (ou contient un format non pris en charge, comme des fichiers copiés).')
          return
        }
        if (consigne) setTexteSaisi((avant) => (avant.trim() ? avant : consigne))
      })
      .catch((e: unknown) => setAvisSaisie(e instanceof Error ? e.message : 'presse-papiers illisible'))
  }, [memoriserFichiersConnus])

  // Dépôt de fichiers (App.tsx) : décrits par Go puis joints ; la barre
  // mini repasse en panneau pour montrer la saisie.
  useEffect(() => {
    const contenus = depot?.contenus ?? []
    if (!depot || (depot.chemins.length === 0 && contenus.length === 0)) return
    if (panneauRef.current === 'vitrine') ouvrirVolet(null) // le fichier joint se voit dans le chat
    let vivant = true
    if (modeRef.current === 'mini') void app.DefinirMode('compact')
    const lire = depot.chemins.length === 0
      ? lireContenus(contenus)
      : app.DecrireFichiers(depot.chemins).then((infos) =>
        contenus.length > 0 && infos.length > 0 && infos.every((i) => i.erreur === 'chemin non autorisé')
          ? lireContenus(contenus)
          : infos)
    void lire
      .then((infos) => {
        if (vivant) joindre(infos)
      })
      .catch((e: unknown) => {
        if (vivant) setAvisSaisie(e instanceof Error ? e.message : 'fichiers illisibles')
      })
    return () => {
      vivant = false
    }
  }, [depot, joindre, ouvrirVolet])

  // Ctrl+V d'une image ou d'un fichier copié. Un texte copié (même avec son
  // image, comme depuis Word ou Excel) se colle normalement.
  useEffect(() => {
    const coller = (e: ClipboardEvent) => {
      const contenus = Array.from(e.clipboardData?.files ?? [])
      const cible = e.target instanceof Element ? e.target : null
      const ailleurs = cible?.closest('input, textarea, select, [contenteditable="true"]')
      if (e.defaultPrevented || contenus.length === 0 || panneauRef.current !== null) return
      if (ailleurs && !ailleurs.closest('.barre-saisie')) return
      if (e.clipboardData?.getData('text/plain').trim()) return
      e.preventDefault()
      void lireContenus(contenus)
        .then(joindre)
        .catch(() => setAvisSaisie('image copiée illisible'))
    }
    document.addEventListener('paste', coller)
    return () => document.removeEventListener('paste', coller)
  }, [joindre])

  const arreter = useCallback(() => {
    // Lot 14c : clic sur Arrêter = bloc disparu aussitôt ; le nettoyage Go
    // (cancel) continue en arrière-plan.
    arreterVoix()
    erreurTourRef.current = true
    directMasque.current = true
    setDirect(null)
    // Lot 19-5 : Stop visible répond en moins d'une seconde — le volet
    // d'accord et la proposition de suite se ferment tout de suite.
    setAutorisation(null)
    setSuiteProposee(false)
    app.Arreter()
  }, [])

  const masquerDirect = useCallback(() => {
    directMasque.current = true
    setDirect(null)
    app.MasquerDirect()
  }, [])

  // Lot 14j-1 : aperçu et actions « Ouvrir avec » / « Afficher dans le dossier »
  // (toujours sur clic de l'utilisateur).
  const ouvrirApercu = useCallback((f: Fichier, images?: Fichier[]) => {
    setApercu({ fichier: f, images })
  }, [])
  // Lot 14l : lecture d'une réponse (bouton Écouter), réglages du moment.
  const samagent = lireSamagent(parametres)
  const modeSam = lireMode(parametres)
  const aliasActif = samagent[modeSam].choix
  const etatRaisonnement = etatReflexion(
    samagent[modeSam][aliasActif], modeleDeLAlias(samagent[modeSam][aliasActif], modeles), modeSam)
  const changerSamagent = useCallback(
    (suivant: Samagent) => changerParametre('samagent', suivant), [changerParametre])
  // Jauge et usage : relus à l'ouverture, à chaque fin de réponse et quand on
  // change de discussion. Fermée, seulement si la personne compacte elle-même.
  const memoireSuivie = reglagesOuverts || !samagent.avance.compact_auto
  useEffect(() => {
    if (enTour || !memoireSuivie) return
    app.ContexteInfo()
    if (reglagesOuverts) app.ListerDepenses()
  }, [enTour, memoireSuivie, reglagesOuverts, numeroDiscussion, samagent.avance.contexte])
  const noterReponse = useCallback((id: string, valeur: number) => {
    if (!id || ![1, -1, 0].includes(valeur)) return
    const avant = reactionsRef.current[id] ?? 0
    const suite = { ...reactionsRef.current }
    if (valeur === 0) delete suite[id]
    else suite[id] = valeur as 1 | -1
    reactionsRef.current = suite
    setReactions(suite)
    const revenir = () => {
      const retour = { ...reactionsRef.current }
      if (avant === 0) delete retour[id]
      else retour[id] = avant
      reactionsRef.current = retour
      setReactions(retour)
    }
    void Promise.resolve()
      .then(() => app.NoterReponse(id, valeur))
      .then((r) => {
        if (r?.nom === 'erreur') {
          revenir()
          setBulleSysteme(r.message || 'Réaction non enregistrée')
        }
      })
      .catch(() => {
        revenir()
        setBulleSysteme('Réaction non enregistrée : SAM ne répond pas')
      })
  }, [])
  const lireReponse = useCallback((id: string, texte: string) => {
    setErreurVoix(null)
    lireVoix(id, texte, {
      voixNom: parametres.voix_nom ?? '',
      vitesse: parametres.voix_vitesse ?? 1,
    })
  }, [parametres.voix_nom, parametres.voix_vitesse])
  const ouvrirAvecFichier = useCallback((f: Fichier) => {
    if (f.id) void Promise.resolve(app.OuvrirAvec(f.id)).then((r) => { if (r?.erreur) setAvisSaisie(r.erreur) }).catch(() => undefined)
  }, [])
  const afficherFichierDossier = useCallback((f: Fichier) => {
    if (f.id) void Promise.resolve(app.AfficherDansDossier(f.id)).then((r) => { if (r?.erreur) setAvisSaisie(r.erreur) }).catch(() => undefined)
  }, [])

  const annulerNoteClasseur = useCallback((noteId: string) => {
    if (!noteId) return
    setNotesClasseur((avant) => avant.filter((n) => n.note_id !== noteId))
    void Promise.resolve()
      .then(() => app.ClasseurAnnulerNote(noteId))
      .then((r) => {
        setClasseurVersion((v) => v + 1)   // après l'effacement, pas avant
        if (r?.erreur) setBulleSysteme(String(r.erreur))
      })
      .catch(() => undefined)
  }, [])
  const ouvrirFicheClasseur = useCallback((cle: string) => {
    if (!cle) return
    setFicheClasseurDemandee(cle)
    ouvrirVolet('memoire')
  }, [ouvrirVolet])

  const continuer = useCallback((valeur: boolean) => {
    app.Continuer(valeur)
    setSuiteProposee(false)
  }, [])

  const nouvelleSession = useCallback(() => {
    arreterTousMedias()
    arreterVoix()
    setLectureAuto(false)
    setReactions({})
    reactionsRef.current = {}
    setRaisonnements({})
    setMetas({})
    setColonneRaisonnement(null)
    setNotesClasseur([])
    setLimiteClasseur('')
    setFicheClasseurDemandee(null)
    app.NouvelleSession()
  }, [])

  // Garde-fou (plan mémoire-sessions) : la poubelle ne supprime plus directement.
  // On demande d'abord le compteur au pont, le volet s'affiche à la réponse.
  const demanderSuppression = useCallback(
    (id: string) => {
      const cible = sessions.find((s) => s.id === id)
      setSuppression({ id, titre: cible?.titre || 'Sans titre', nombre: null })
      app.CompterMemos(id)
    },
    [sessions],
  )

  const confirmerSuppression = useCallback(() => {
    if (!suppression) return
    const { id } = suppression
    arreterVoix()
    setSuppression(null)
    app.SupprimerSession(id) // envoi sec : refresh via pont:ok {supprime}
    if (id === sessionActive) {
      memoriserSession(null) // l'id reviendra via la réponse new_session
      app.NouvelleSession() // l'active est partie : repartir sur une vierge
    }
  }, [suppression, sessionActive])

  const renommerSession = useCallback((id: string, titre: string) => {
    app.RenommerSession(id, titre) // envoi sec : refresh via pont:ok {renomme} (Fix A revue)
  }, [])

  const memoriser = useCallback((texte: string) => {
    app.Memoriser(texte)
  }, [])

  const oublier = useCallback((n: number) => {
    app.Oublier(String(n))
  }, [])

  const compacter = useCallback(() => {
    setCompactage('en-cours')
    app.Compacter()
  }, [])

  const basculerDictee = useCallback(() => {
    arreterVoix()
    if (dicteeEnCours) {
      // Arrêt : le transcript s'insère dans la saisie (jamais envoyé direct).
      void app
        .DicteeArreter()
        .then((res: ResultatDictee) => {
          setDicteeEnCours(false)
          setDebutDictee(null)
          if (res.erreur) {
            setErreurDictee(res.erreur)
          } else if (res.texte) {
            setErreurDictee(null)
            setTexteSaisi((prev) => (prev ? `${prev.replace(/\s*$/, '')} ${res.texte}` : (res.texte ?? '')))
          } else {
            setErreurDictee(null) // silence : retour au repos, sans alerte
          }
        })
        .catch((e: unknown) => {
          setDicteeEnCours(false)
          setDebutDictee(null)
          setErreurDictee(e instanceof Error ? e.message : 'dictée impossible')
        })
      return
    }
    setErreurDictee(null)
    setDicteeEnCours(true) // état affiché aussitôt (Hex peut être lent au 1er appel)
    setDebutDictee(Date.now())
    void app
      .DicteeDemarrer()
      .then((res: ResultatDictee) => {
        if (res.erreur) {
          setDicteeEnCours(false)
          setDebutDictee(null)
          setErreurDictee(res.erreur)
        }
      })
      .catch((e: unknown) => {
        setDicteeEnCours(false)
        setDebutDictee(null)
        setErreurDictee(e instanceof Error ? e.message : 'dictée impossible')
      })
  }, [dicteeEnCours])

  const annulerDictee = useCallback(() => {
    if (!dicteeEnCours) return
    // Annuler libère quand même le micro côté Hex (stop), mais le texte est
    // jeté : rien n'est inséré, rien n'est envoyé (cf. test « Annuler »).
    void app
      .DicteeArreter()
      .then(() => {
        setDicteeEnCours(false)
        setDebutDictee(null)
        setErreurDictee(null)
      })
      .catch((e: unknown) => {
        setDicteeEnCours(false)
        setDebutDictee(null)
        setErreurDictee(e instanceof Error ? e.message : 'dictée impossible')
      })
  }, [dicteeEnCours])


  return { afficherFichierDossier, aliasActif, analyserPressePapiers, annulerDictee, annulerNoteClasseur,
  arreter, basculerDictee, changerSamagent, choisirFichiers, compacter, confirmerSuppression, continuer,
  demanderSuppression, etatRaisonnement, joindre, lireReponse, masquerDirect, memoireSuivie, memoriser,
  modeSam, noterReponse, nouvelleSession, oublier, ouvrirApercu, ouvrirAvecFichier, ouvrirFicheClasseur,
  renommerSession, samagent }
}
