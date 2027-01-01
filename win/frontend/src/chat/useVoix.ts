import { commandeMedia } from '../commandeMedia'
import { useSommeil, humeurDe } from '../etat-robot'
import { piloterMedia } from '../media'
import { type ResultatDictee, type ResultatVocal } from '../parametres'
import { estStopOuMerci, estCommandeSlash, DetecteurSilence } from '../parler'
import { lire as lireVoix, arreter as arreterVoix } from '../voix'
import { app, souscrire } from '../wails'
import { useEffect, useRef, useCallback } from 'react'
import { LARGEUR_ETROITE, LARGEUR_LISTE } from './outils'
import type { useTour } from './useTour'
import type { useEtats } from './useEtats'

export function useVoix(p: ReturnType<typeof useTour> & ReturnType<typeof useEtats>) {
  const { activiteRobot, autorisation, autorisationRef, changerParametre, demarrerEcouteParlerRef,
  dernierEnvoiBrut, dicteeEnCours, dicteeEnCoursRef, direct, directMasque, eclairRobot, enTour, enTourRef,
  envoyer, etatParler, etatParlerRef, fenetreAvantParler, fluxMicroRef, godmodeAttente, godmodeAttenteRef,
  minuteurMessageParler, minuteursParler, pageUtilisee, parametres, parametresRef, parlerTourRef,
  setAutorisation, setDebutDictee, setDicteeEnCours, setDirect, setErreurDictee, setEtatParler, setEtroit,
  setListeSansPlace, setMessageParler, setNiveauMicro, setPartage, skillsRef, statutDictee, suiteProposee,
  suiteProposeeRef, voixEtat, voixEtatRef } = p
  // ── lot 14n : « Parler à SAM » ──
  useEffect(() => { etatParlerRef.current = etatParler }, [etatParler])
  useEffect(() => { enTourRef.current = enTour }, [enTour])

  // Lot 14d : apparition du bloc écran direct quand SAM utilise page.py.
  // Rien n'émet pont:navigateur_direct pour page.py (seul le gestionnaire
  // browse Go l'émet, sur commande browse) : pendant un tour où SAM a cité
  // page.py, on sonde EcranPageInfo (lecture de service.json côté Go,
  // bornée au tour, 400 ms) et on monte le bloc dès que le service répond
  // — y compris tour court : le service démarre pendant « ouvrir », le
  // sondage le voit, NavigateurDirect ouvre aussitôt le flux. Service
  // resté d'un tour précédent sans page.py cité : aucun bloc. Bloc déjà
  // actif (browse ou page) : pas de sondage ; si browse se termine
  // (événement fin) et que page.py a été cité, le sondage reprend.
  // Masqué/Arrêter/réglages éteints : jamais monté.
  const directPagePossible =
    enTour &&
    parametres.navigateur_direct !== false &&
    parametres.page_sans_fenetre !== false
  useEffect(() => {
    if (!directPagePossible || direct !== null) return
    let arrete = false
    const sonder = async () => {
      if (arrete || directMasque.current || !pageUtilisee.current) return
      try {
        const infos = await app.EcranPageInfo?.()
        if (arrete || directMasque.current || !infos?.url || !infos.jeton) return
        setDirect(
          (avant) =>
            avant ?? { etat: 'actif', titre: '', domaine: '', image: '', source: 'page' },
        )
      } catch {
        // Binding absent/échec : pas de bloc, comportement actuel.
      }
    }
    void sonder()
    const minuteur = window.setInterval(() => void sonder(), 400)
    return () => {
      arrete = true
      window.clearInterval(minuteur)
    }
  }, [directPagePossible, direct])
  useEffect(() => { autorisationRef.current = autorisation }, [autorisation])
  useEffect(() => { godmodeAttenteRef.current = godmodeAttente }, [godmodeAttente])
  useEffect(() => { suiteProposeeRef.current = suiteProposee }, [suiteProposee])
  useEffect(() => { dicteeEnCoursRef.current = dicteeEnCours }, [dicteeEnCours])
  useEffect(() => { voixEtatRef.current = voixEtat.etat }, [voixEtat.etat])

  // Lot 16C « Présence de SAM » : prévenir Go quand SAM est occupé
  // (répond, écoute — dictée ou « Parler à SAM » — ou parle) pour
  // qu'aucun message de présence ne parte pendant ce temps. Envoi
  // seulement au changement, premier envoi au montage pour resync
  // après rechargement ; binding absent (vieux double de test,
  // hors Wails) = silence, jamais d'exception dans un effet.
  const attenteRobot = autorisation !== null || suiteProposee || godmodeAttente
  const ecouteRobot = dicteeEnCours || etatParler === 'ecoute'
  const dortRobot = useSommeil(enTour || attenteRobot || ecouteRobot)
  const humeurRobot = humeurDe({
    attente: attenteRobot, ecoute: ecouteRobot, enTour, activite: activiteRobot,
    eclair: eclairRobot, dort: dortRobot,
  })
  const samActif = enTour || dicteeEnCours || etatParler !== 'repos' || voixEtat.etat === 'lecture'
  const samActifEnvoye = useRef<boolean | null>(null)
  useEffect(() => {
    if (samActifEnvoye.current === samActif) return
    samActifEnvoye.current = samActif
    try {
      void app.PresenceEtatSam(samActif)?.catch(() => undefined)
    } catch { /* hors application de bureau */ }
  }, [samActif])

  const direParler = useCallback((texte: string) => {
    const reglages = parametresRef.current
    lireVoix('parler-sam', texte, {
      voixNom: reglages.voix_nom ?? '', vitesse: reglages.voix_vitesse ?? 1,
    })
  }, [])

  const nettoyerParler = useCallback(() => {
    minuteursParler.current.forEach((m) => window.clearTimeout(m))
    minuteursParler.current = []
    fluxMicroRef.current?.arreter()
    fluxMicroRef.current = null
    setNiveauMicro(0)
  }, [])

  const terminerParler = useCallback(() => {
    nettoyerParler()
    parlerTourRef.current = false
    setEtatParler('repos')
    setMessageParler('')
    const avant = fenetreAvantParler.current
    fenetreAvantParler.current = null
    if (avant) void app.ParlerTermine(avant.cacheAvant, avant.modeAvant).catch(() => undefined)
  }, [nettoyerParler])

  const terminerParlerAvecMessage = useCallback((message: string) => {
    nettoyerParler()
    parlerTourRef.current = false
    setEtatParler('repos')
    setMessageParler(message)
    if (minuteurMessageParler.current !== null) {
      window.clearTimeout(minuteurMessageParler.current)
    }
    minuteurMessageParler.current = window.setTimeout(() => {
      minuteurMessageParler.current = null
      terminerParler()
    }, 6000)
  }, [nettoyerParler, terminerParler])

  const terminerEcouteParler = useCallback(() => {
    if (etatParlerRef.current !== 'ecoute') return
    nettoyerParler()
    setEtatParler('transcription')
    setMessageParler('Je transcris')
    void app.DicteeArreter().then((res: ResultatDictee) => {
      setDicteeEnCours(false)
      setDebutDictee(null)
      const texte = (res.texte ?? '').trim()
      if (res.erreur) {
        direParler(res.erreur)
        terminerParlerAvecMessage(res.erreur)
        return
      }
      if (!texte || estStopOuMerci(texte)) {
        terminerParler()
        return
      }
      if (estCommandeSlash(texte)) {
        direParler('Les commandes ne passent pas par la voix.')
        terminerParlerAvecMessage('Les commandes ne passent pas par la voix.')
        return
      }
      if (godmodeAttenteRef.current || suiteProposeeRef.current) {
        direParler("Réponds à l'écran.")
        terminerParlerAvecMessage("Réponds à l'écran.")
        return
      }
      const action = commandeMedia(texte)
      const fait = action && piloterMedia(action)
      if (fait) {
        terminerParlerAvecMessage(fait)
        return
      }
      parlerTourRef.current = true
      setEtatParler('reflexion')
      setMessageParler('Je réfléchis')
      dernierEnvoiBrut.current = texte
      app.EnvoyerMessageVocal(texte)
      envoyer({ type: 'messageUtilisateur', texte })
    }).catch((e: unknown) => {
      setDicteeEnCours(false)
      terminerParlerAvecMessage(e instanceof Error ? e.message : 'transcription impossible')
    })
  }, [direParler, envoyer, nettoyerParler, terminerParler, terminerParlerAvecMessage])

  const demarrerEcouteParler = useCallback(() => {
    if (statutDictee && !statutDictee.disponible) {
      direParler('Hex est absent. Ouvre les paramètres, section voix.')
      terminerParlerAvecMessage('Hex est absent : voir Paramètres > Voix.')
      return
    }
    arreterVoix()
    setEtatParler('ecoute')
    setMessageParler("Je t'écoute")
    setDicteeEnCours(true)
    setDebutDictee(Date.now())
    const lancerHex = (essai: number) => {
      void app.DicteeDemarrer().then((res: ResultatDictee) => {
        if (!res.erreur) return
        if (essai === 0 && etatParlerRef.current === 'ecoute') {
          window.setTimeout(() => lancerHex(1), 700)
          return
        }
        setDicteeEnCours(false)
        direParler(res.erreur)
        terminerParlerAvecMessage(res.erreur)
      }).catch((e: unknown) => {
        setDicteeEnCours(false)
        terminerParlerAvecMessage(e instanceof Error ? e.message : 'micro impossible')
      })
    }
    lancerHex(0)
    // Niveau micro + fin de phrase (audio ni enregistré ni envoyé).
    const detecteur = new DetecteurSilence()
    let parle = false
    const minuteur8 = window.setTimeout(() => {
      // Rien détecté en 8 s : on transcrit quand même (Hex rend vide si
      // c'est vraiment du silence, SAM se rendort).
      if (!parle) terminerEcouteParler()
    }, 8000)
    const minuteur60 = window.setTimeout(() => terminerEcouteParler(), 60_000)
    minuteursParler.current.push(minuteur8, minuteur60)
    const media = navigator.mediaDevices
    if (!media?.getUserMedia) {
      window.clearTimeout(minuteur8)
      setMessageParler("Je t'écoute — appuie encore pour terminer.")
      return
    }
    void media.getUserMedia({ audio: true }).then((flux) => {
      if (etatParlerRef.current !== 'ecoute') {
        flux.getTracks().forEach((t) => t.stop())
        return
      }
      const contexte = new AudioContext()
      const source = contexte.createMediaStreamSource(flux)
      const analyseur = contexte.createAnalyser()
      analyseur.fftSize = 512
      source.connect(analyseur)
      const donnees = new Uint8Array(analyseur.fftSize)
      const intervalle = window.setInterval(() => {
        analyseur.getByteTimeDomainData(donnees)
        let somme = 0
        for (const v of donnees) somme += ((v - 128) / 128) ** 2
        const niveau = Math.sqrt(somme / donnees.length)
        setNiveauMicro(Math.min(1, niveau * 4))
        if (detecteur.mesurer(niveau, Date.now())) terminerEcouteParler()
        if (detecteur.aParle) parle = true
      }, 100)
      fluxMicroRef.current = {
        arreter: () => {
          window.clearInterval(intervalle)
          flux.getTracks().forEach((t) => t.stop())
          void contexte.close().catch(() => undefined)
        },
      }
    }).catch(() => {
      window.clearTimeout(minuteur8)
      setMessageParler("Je t'écoute — micro du navigateur refusé, appuie encore pour terminer.")
    })
  }, [direParler, nettoyerParler, statutDictee, terminerEcouteParler, terminerParler, terminerParlerAvecMessage])

  useEffect(() => { demarrerEcouteParlerRef.current = demarrerEcouteParler }, [demarrerEcouteParler])

  const annulerParler = useCallback(() => {
    if (etatParlerRef.current === 'ecoute') {
      nettoyerParler()
      void app.DicteeArreter().catch(() => undefined)
      setDicteeEnCours(false)
    }
    arreterVoix()
    terminerParler()
  }, [nettoyerParler, terminerParler])

  const appuiParler = useCallback((cacheAvant: boolean, modeAvant: string) => {
    if (minuteurMessageParler.current !== null) {
      window.clearTimeout(minuteurMessageParler.current)
      minuteurMessageParler.current = null
    }
    if (!fenetreAvantParler.current) {
      fenetreAvantParler.current = { cacheAvant, modeAvant }
    }
    if (etatParlerRef.current === 'ecoute') {
      terminerEcouteParler()
      return
    }
    if (godmodeAttenteRef.current || suiteProposeeRef.current) {
      terminerParlerAvecMessage("Réponds à l'écran")
      direParler("Réponds à l'écran.")
      void app.DefinirMode('compact')
      return
    }
    if (autorisationRef.current !== null) {
      setEtatParler('accord')
      setMessageParler('Attend ton accord')
      direParler("J'ai besoin de ton accord à l'écran.")
      const avant = fenetreAvantParler.current
      if (avant.cacheAvant || avant.modeAvant === 'mini') void app.DefinirMode('compact')
      return
    }
    // Travail en cours AVANT la parole : « Je suis encore dessus » se lit
    // pendant le tour, un appui ne doit pas lancer d'écoute.
    if (enTourRef.current) {
      direParler('Je suis encore dessus.')
      if (!parlerTourRef.current) {
        terminerParlerAvecMessage('Je suis encore dessus')
      } else {
        setMessageParler('Je suis encore dessus')
      }
      return
    }
    if (dicteeEnCoursRef.current) {
      terminerParlerAvecMessage('Le micro est déjà utilisé')
      return
    }
    if (voixEtat.etat === 'lecture') {
      arreterVoix()
      demarrerEcouteParler()
      return
    }
    demarrerEcouteParler()
  }, [demarrerEcouteParler, direParler, terminerEcouteParler, terminerParler,
    terminerParlerAvecMessage, voixEtat.etat])

  useEffect(() => {
    try {
      return souscrire('parler:appui', (d: { cacheAvant?: boolean; modeAvant?: string }) => {
        appuiParler(d?.cacheAvant === true, d?.modeAvant ?? 'complet')
      })
    } catch {
      return undefined
    }
  }, [appuiParler])

  // Échap annule l'écoute ; fermeture/veille : micro arrêté.
  useEffect(() => {
    const touche = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && etatParlerRef.current === 'ecoute') {
        e.preventDefault()
        e.stopPropagation()
        annulerParler()
      }
    }
    const fermeture = () => {
      if (etatParlerRef.current === 'ecoute') annulerParler()
    }
    window.addEventListener('keydown', touche, true)
    window.addEventListener('pagehide', fermeture)
    window.addEventListener('beforeunload', fermeture)
    return () => {
      window.removeEventListener('keydown', touche, true)
      window.removeEventListener('pagehide', fermeture)
      window.removeEventListener('beforeunload', fermeture)
    }
  }, [annulerParler])

  // Suite de conversation : après la réponse lue, réécoute 8 s (jamais
  // pendant qu'il parle). Sinon, fenêtre remise comme avant.
  const voixPrecedente = useRef(voixEtat.etat)
  useEffect(() => {
    const avant = voixPrecedente.current
    voixPrecedente.current = voixEtat.etat
    if (avant !== 'lecture' || voixEtat.etat !== 'arret') return
    if (etatParlerRef.current !== 'reponse' || !parlerTourRef.current) return
    parlerTourRef.current = false
    if (parametresRef.current.voix_continuer !== false) {
      demarrerEcouteParler()
    } else {
      terminerParler()
    }
  }, [voixEtat.etat, demarrerEcouteParler, terminerParler])

  // ── vocal (mode_audio vocal : l'audio part, SAM transcrit) ──
  function blobVersBase64(blob: Blob): Promise<string> {
    return new Promise((resolve, reject) => {
      const lecteur = new FileReader()
      lecteur.onload = () => {
        const url = String(lecteur.result ?? '')
        const virgule = url.indexOf(',')
        resolve(virgule >= 0 ? url.slice(virgule + 1) : '')
      }
      lecteur.onerror = () => reject(new Error('lecture audio impossible'))
      lecteur.readAsDataURL(blob)
    })
  }

  const demarrerVocal = useCallback(() => {
    arreterVoix()
    setErreurDictee(null)
    setDicteeEnCours(true)
    setDebutDictee(Date.now())
  }, [])

  const envoyerVocal = useCallback((blob: Blob, extension: string, dureeSec: number) => {
    setDicteeEnCours(false)
    setDebutDictee(null)
    void blobVersBase64(blob)
      .then((b64) => app.EnvoyerVocal(b64, extension, dureeSec))
      .then((res: ResultatVocal) => {
        if (res.erreur) setErreurDictee(res.erreur)
      })
      .catch((e: unknown) => {
        setErreurDictee(e instanceof Error ? e.message : 'vocal illisible')
      })
  }, [])

  const annulerVocal = useCallback(() => {
    // Enregistreur déjà jeté côté barre : on ne fait que retomber au repos.
    // Surtout : aucun appel Hex ici (rien n'a été dicté).
    setDicteeEnCours(false)
    setDebutDictee(null)
    setErreurDictee(null)
  }, [])

  const erreurVocale = useCallback((message: string) => {
    setDicteeEnCours(false)
    setDebutDictee(null)
    setErreurDictee(message)
  }, [])

  const partager = useCallback(() => {
    void app
      .Partager()
      .then(setPartage)
      .catch((e: unknown) => {
        setPartage({
          disponible: true,
          actif: false,
          erreur: e instanceof Error ? e.message : 'partage impossible',
        })
      })
  }, [])

  const arreterPartage = useCallback(() => {
    void app
      .ArreterPartage()
      .then(() => app.StatutPartage())
      .then(setPartage)
      .catch(() => {
        setPartage({ disponible: true, actif: false })
      })
  }, [])


  // M5 : bascule depuis la ref synchrone — deux clics rapides avant re-render
  // calculent depuis la même valeur fraîche, pas depuis une prop périmée.
  const basculerSkill = useCallback(
    (nom: string) => {
      const cur = skillsRef.current
      changerParametre(
        'skills_actifs',
        cur.includes(nom) ? cur.filter((s) => s !== nom) : [...cur, nom],
      )
    },
    [changerParametre],
  )

  const repondreAutorisation = useCallback(
    (autoriser: boolean, session: boolean, elever: boolean, reporter = false) => {
      void app.Autoriser(autoriser, session, elever, reporter)
      setAutorisation(null) // le tour reprend (ou s'interrompt) côté pont
    },
    [],
  )

  // Fenêtre complète étroite : marges de la conversation réduites.
  useEffect(() => {
    const surRedim = () => {
      setEtroit(window.innerWidth < LARGEUR_ETROITE)
      setListeSansPlace(window.innerWidth < LARGEUR_LISTE)
    }
    window.addEventListener('resize', surRedim)
    return () => window.removeEventListener('resize', surRedim)
  }, [])
  return { annulerParler, annulerVocal, appuiParler, arreterPartage, attenteRobot, basculerSkill,
  blobVersBase64, demarrerEcouteParler, demarrerVocal, direParler, directPagePossible, dortRobot,
  ecouteRobot, envoyerVocal, erreurVocale, humeurRobot, nettoyerParler, partager, repondreAutorisation,
  samActif, samActifEnvoye, terminerEcouteParler, terminerParler, terminerParlerAvecMessage, voixPrecedente }
}
