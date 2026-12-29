// Premier lancement (lot 19-1) : quatre étapes, un seul sujet par écran.
// 1 Bienvenue : un seul mot de passe (il sert aussi de mot de passe
// d'application). 2 Active SAM : fichier d'activation + code, ou sa
// propre clé (un fournisseur, un champ). 3 Ta société : imprimée sur les
// documents, « Plus tard » possible. 4 C'est prêt : test réel de
// la connexion, puis Commencer. Rien n'est perdu si le test échoue :
// le coffre est créé et la connexion faite, Commencer reste possible
// (l'échec vient souvent du réseau du moment) et Réessayer relance
// seulement le test.
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { app, type VerdictLicence } from './wails'
import { NumeroPC } from './Licence'
import logo from './assets/logo-marexgen.png'
import logoSombre from './assets/logo-marexgen-sombre.png'
import { paletteAmorce, themeAmorce } from './parametres'
import { FOURNISSEURS_ACTIVATION, raisonEchecTest } from './activation'
import { Fond } from './components/panneaux/monpc-dessins'
import { RondChargement } from './Chargement'
import { avecDelai } from './delai'

interface PremierLancementProps {
  onReussite: () => void
}

type Etape = 1 | 2 | 3 | 4
type Mode = 'fichier' | 'cle'
type EtatTest = 'en-cours' | 'ok' | 'echec' | 'sans-test'

const TITRES: Record<Etape, string> = {
  1: 'Bienvenue',
  2: 'Active SAM',
  3: 'Ta société',
  4: 'C’est prêt',
}

const CHAMPS_SOCIETE: Array<[string, string]> = [
  ['nom', 'Nom de la société'],
  ['telephone', 'Téléphone'],
  ['adresse', 'Adresse'],
]

export default function PremierLancement({ onReussite }: PremierLancementProps) {
  const [etape, setEtape] = useState<Etape>(1)
  const [motDePasse, setMotDePasse] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [mode, setMode] = useState<Mode>('fichier')
  const [fichierNom, setFichierNom] = useState('')
  const [code, setCode] = useState('')
  const [fournisseur, setFournisseur] = useState(FOURNISSEURS_ACTIVATION[0]?.id ?? 'deepseek')
  const [cle, setCle] = useState('')
  // Lot 19-3 : numéro de ce PC (étape 2, en haut) et licence donnée
  // à part ; celle du fichier d'activation n'a rien à saisir.
  const [licenceTexte, setLicenceTexte] = useState('')
  const sansLicence = useRef(false)
  const [verdictLicence, setVerdictLicence] = useState<VerdictLicence | null>(null)
  useEffect(() => {
    if (etape === 2) void app.LicenceEtat().then(setVerdictLicence)
  }, [etape])
  const [erreur, setErreur] = useState<string | null>(null)
  const [enCours, setEnCours] = useState(false)
  // Coffre déjà créé mais connexion refusée : réessayer ne recrée rien,
  // on retente seulement la connexion (jamais d'écrasement).
  const [cree, setCree] = useState(false)
  const [fournisseurCree, setFournisseurCree] = useState('')
  const [etatTest, setEtatTest] = useState<EtatTest>('sans-test')
  const [raisonTest, setRaisonTest] = useState('')
  const [societe, setSociete] = useState<Record<string, string>>({})
  const [logoChoisi, setLogoChoisi] = useState(false)

  async function choisirLogo() {
    setErreur(null)
    const r = await app.DocumentsChoisirLogo()
    if (r.erreur) setErreur(r.erreur)
    else if (r.reglages) setLogoChoisi(true)
  }

  async function enregistrerSociete(evenement: FormEvent) {
    evenement.preventDefault()
    if (enCours) return
    setErreur(null)
    if (!societe.nom?.trim()) {
      setErreur('Écris le nom de ta société, ou choisis « Plus tard ».')
      return
    }
    setEnCours(true)
    try {
      // Réglages relus : le logo choisi juste avant est déjà dedans.
      const etat = await avecDelai(app.DocumentsLire())
      if (!etat.reglages) {
        setErreur(etat.erreur ?? 'Enregistrement impossible. Choisis « Plus tard ».')
        return
      }
      const r = await avecDelai(app.DocumentsEnregistrer({
        reglages: { ...etat.reglages, societe: { ...etat.reglages.societe, ...societe } },
        annee: etat.annee,
      }))
      if (r.erreur) setErreur(r.erreur)
      else setEtape(4)
    } catch {
      setErreur('Enregistrement impossible. Choisis « Plus tard ».')
    } finally {
      setEnCours(false)
    }
  }

  function allerEtape2(evenement: FormEvent) {
    evenement.preventDefault()
    setErreur(null)
    if (!motDePasse) {
      setErreur('Choisis un mot de passe.')
      return
    }
    if (motDePasse !== confirmation) {
      setErreur('Les deux mots de passe diffèrent.')
      return
    }
    setEtape(2)
  }

  async function choisirFichier() {
    if (enCours) return
    setErreur(null)
    setEnCours(true)
    try {
      // Sans délai : la personne peut prendre son temps pour trouver le fichier.
      const rep = await app.ActivationChoisir()
      if (rep?.annule) return
      if (rep?.erreur) {
        setErreur(rep.erreur)
        return
      }
      if (rep?.nom) setFichierNom(rep.nom)
    } catch {
      setErreur('Choix du fichier impossible : l’application ne répond pas.')
    } finally {
      setEnCours(false)
    }
  }

  async function testerConnexion(idFournisseur: string) {
    if (!idFournisseur) {
      setEtatTest('sans-test')
      return
    }
    setEtatTest('en-cours')
    setRaisonTest('')
    try {
      const r = await avecDelai(app.FournisseurTester(idFournisseur))
      const raison = raisonEchecTest(r?.etat ?? '', r?.message ?? '')
      if (raison === null) {
        setEtatTest('ok')
      } else {
        setEtatTest('echec')
        setRaisonTest(raison)
      }
    } catch {
      setEtatTest('echec')
      setRaisonTest('Pas de connexion à internet, ou le service ne répond pas. Vérifie ta connexion, puis réessaie.')
    }
  }

  async function activer(evenement: FormEvent) {
    evenement.preventDefault()
    if (enCours) return
    setErreur(null)
    if (!cree && mode === 'fichier') {
      if (!fichierNom) {
        setErreur('Choisis d’abord le fichier d’activation.')
        return
      }
      if (!code.trim()) {
        setErreur('Écris le code reçu avec le fichier.')
        return
      }
    }
    if (!cree && mode === 'cle' && !cle.trim()) {
      setErreur('Colle ta clé.')
      return
    }
    setEnCours(true)
    try {
      let idFournisseur = fournisseurCree
      if (!cree) {
        const rep = mode === 'fichier'
          ? await avecDelai(app.PremierLancementActivation(motDePasse, code.trim(), licenceTexte.trim()))
          : await avecDelai(app.PremierLancementCle(motDePasse, fournisseur, cle.trim(), licenceTexte.trim()))
        if (rep?.nom !== 'ok') {
          setErreur(rep?.message?.trim() || 'Activation refusée. Vérifie le fichier et le code.')
          return
        }
        idFournisseur = rep.fournisseur?.trim() || (mode === 'cle' ? fournisseur : '')
        setFournisseurCree(idFournisseur)
        setCree(true)
        setCle('')
        setCode('')
        sansLicence.current = rep.licence_presente === false
      }
      const auth = await avecDelai(app.Authentifier(motDePasse))
      if (auth?.nom !== 'auth_ok') {
        setErreur(auth?.message?.trim() || 'C’est créé, mais la connexion a échoué. Réessaie.')
        return
      }
      if (sansLicence.current) {
        // Sans licence, la suite serait refusée : l'écran de licence prend
        // le relais. La société se remplit ensuite dans Paramètres.
        onReussite()
        return
      }
      setEtape(3)
      void testerConnexion(idFournisseur)
    } catch {
      setErreur('Activation impossible : l’application ne répond pas.')
    } finally {
      setEnCours(false)
    }
  }

  const theme = themeAmorce()
  return (
    <div className="ecran-login mp-theme" data-theme={theme} data-palette={paletteAmorce()}>
      <Fond />
      <div className="carte-login">
        <img src={theme === 'sombre' ? logoSombre : logo}
             alt="Logo MarexGen" className="logo-login" />
        <h1>MarexGen</h1>
        <p className="etape-login">Étape {etape} sur 4</p>
        <h2 className="titre-etape-login">{TITRES[etape]}</h2>

        {etape === 1 && (
          <form onSubmit={allerEtape2}>
            <p className="sous-titre-login">Choisis le mot de passe qui ouvrira MarexGen.</p>
            <label htmlFor="champ-mdp">Mot de passe</label>
            <input
              id="champ-mdp"
              type="password"
              autoComplete="new-password"
              autoFocus
              value={motDePasse}
              onChange={(e) => setMotDePasse(e.target.value)}
            />
            <label htmlFor="champ-mdp-confirmation">Confirmer le mot de passe</label>
            <input
              id="champ-mdp-confirmation"
              type="password"
              autoComplete="new-password"
              value={confirmation}
              onChange={(e) => setConfirmation(e.target.value)}
            />
            <p className="sous-titre-login">Garde-le bien : personne ne peut le retrouver.</p>
            {erreur && (
              <p className="erreur-login" role="alert">
                {erreur}
              </p>
            )}
            <button type="submit" className="bouton-connexion">
              Continuer
            </button>
          </form>
        )}

        {etape === 2 && (
          <form onSubmit={activer}>
            <NumeroPC verdict={verdictLicence} />
            {mode === 'fichier' ? (
              <>
                <p className="sous-titre-login">
                  La personne qui t’a donné MarexGen t’a remis un fichier
                  « Activation » et un code. Choisis le fichier, puis écris le code.
                </p>
                <button
                  type="button"
                  className="bouton-connexion"
                  disabled={enCours}
                  onClick={() => void choisirFichier()}
                >
                  Choisir le fichier d’activation
                </button>
                {fichierNom && <p className="sous-titre-login">Fichier : {fichierNom}</p>}
                <label htmlFor="champ-code">Code d’activation</label>
                <input
                  id="champ-code"
                  type="text"
                  autoComplete="off"
                  autoCapitalize="characters"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  disabled={enCours}
                />
                <label htmlFor="champ-licence">Licence (si on te l’a donnée à part)</label>
                <textarea
                  id="champ-licence"
                  className="licence-champ"
                  autoComplete="off"
                  placeholder="MGX1-…"
                  value={licenceTexte}
                  onChange={(e) => setLicenceTexte(e.target.value)}
                  disabled={enCours}
                />
                <p className="sous-titre-login">
                  Tu ne les as pas ? Demande-les-lui : ils se créent dans son MarexGen,
                  Paramètres, « Préparer un autre PC ».
                </p>
              </>
            ) : (
              <>
                <p className="sous-titre-login">Choisis ton fournisseur, puis colle ta clé.</p>
                <label htmlFor="champ-fournisseur">Fournisseur</label>
                <select
                  id="champ-fournisseur"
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
                <label htmlFor="champ-cle">Ta clé</label>
                <input
                  id="champ-cle"
                  type="password"
                  autoComplete="off"
                  value={cle}
                  onChange={(e) => setCle(e.target.value)}
                  disabled={enCours}
                />
                <label htmlFor="champ-licence">Ta licence</label>
                <textarea
                  id="champ-licence"
                  className="licence-champ"
                  autoComplete="off"
                  placeholder="MGX1-…"
                  value={licenceTexte}
                  onChange={(e) => setLicenceTexte(e.target.value)}
                  disabled={enCours}
                />
              </>
            )}
            {enCours && <RondChargement texte="Un moment…" />}
            {erreur && (
              <p className="erreur-login" role="alert">
                {erreur}
              </p>
            )}
            <button type="submit" className="bouton-connexion" disabled={enCours}>
              {enCours ? 'Activation…' : cree ? 'Réessayer' : 'Activer'}
            </button>
            <div className="liens-etape-login">
              <button
                type="button"
                className="lien-discret"
                disabled={enCours}
                onClick={() => {
                  setErreur(null)
                  setEtape(1)
                }}
              >
                Retour
              </button>
              {mode === 'fichier' ? (
                <button
                  type="button"
                  className="lien-discret"
                  disabled={enCours}
                  onClick={() => {
                    setErreur(null)
                    setMode('cle')
                  }}
                >
                  J’ai ma propre clé
                </button>
              ) : (
                <button
                  type="button"
                  className="lien-discret"
                  disabled={enCours}
                  onClick={() => {
                    setErreur(null)
                    setMode('fichier')
                  }}
                >
                  J’ai un fichier d’activation
                </button>
              )}
            </div>
          </form>
        )}

        {etape === 3 && (
          <form onSubmit={enregistrerSociete}>
            <p className="sous-titre-login">
              Elle sera écrite sur tes devis et tes factures. Tu pourras la changer
              dans Paramètres, Documents.
            </p>
            {CHAMPS_SOCIETE.map(([cle, libelle]) => (
              <div key={cle}>
                <label htmlFor={`champ-societe-${cle}`}>{libelle}</label>
                <input
                  id={`champ-societe-${cle}`}
                  type="text"
                  value={societe[cle] ?? ''}
                  onChange={(e) => setSociete((s) => ({ ...s, [cle]: e.target.value }))}
                  disabled={enCours}
                />
              </div>
            ))}
            {erreur && (
              <p className="erreur-login" role="alert">
                {erreur}
              </p>
            )}
            <button type="submit" className="bouton-connexion" disabled={enCours}>
              {enCours ? 'Enregistrement…' : 'Enregistrer'}
            </button>
            <div className="liens-etape-login">
              <button type="button" className="lien-discret" disabled={enCours}
                onClick={() => void choisirLogo()}>
                {logoChoisi ? 'Logo ajouté' : 'Ajouter un logo'}
              </button>
              <button
                type="button"
                className="lien-discret"
                disabled={enCours}
                onClick={() => {
                  setErreur(null)
                  setEtape(4)
                }}
              >
                Plus tard
              </button>
            </div>
          </form>
        )}

        {etape === 4 && (
          <div>
            {etatTest === 'en-cours' && <RondChargement texte="Je vérifie la connexion…" />}
            {etatTest === 'ok' && (
              <p className="sous-titre-login" role="status">
                La connexion marche. SAM est prêt à te répondre.
              </p>
            )}
            {etatTest === 'sans-test' && (
              <p className="sous-titre-login" role="status">
                SAM est prêt à te répondre.
              </p>
            )}
            {etatTest === 'echec' && (
              <>
                <p className="erreur-login" role="alert">
                  {raisonTest}
                </p>
                <p className="sous-titre-login">
                  Rien n’est perdu : ton mot de passe et ton activation sont enregistrés.
                </p>
                <button
                  type="button"
                  className="bouton-connexion"
                  onClick={() => void testerConnexion(fournisseurCree)}
                >
                  Réessayer
                </button>
              </>
            )}
            <button
              type="button"
              className="bouton-connexion"
              disabled={etatTest === 'en-cours'}
              onClick={onReussite}
            >
              {etatTest === 'echec' ? 'Commencer quand même' : 'Commencer'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
