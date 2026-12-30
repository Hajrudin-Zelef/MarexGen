// Seam testable autour des bindings Wails (window.go.main.App), comme win/.
// Sans fenêtre Wails (tests, navigateur), les appels renvoient un état vide
// propre au lieu de planter.

import {
  etatChoixVide,
  type EtatChoix,
  type Etape,
  type LicenceOutil,
  type Progression,
  type Resultat,
  type ResultatChoix,
  type VueOutil,
} from './outils'

const ETAPES: Etape[] = ['telechargement', 'verification', 'installation', 'controle', 'pret', '']

// Lot 19-3 : même licence que MarexGen.
export interface VerdictLicence {
  etat: string
  message: string
  type: string
  fin: string
  numero_pc: string
  peut_travailler: boolean
}

interface Bindings {
  LicenceEtat(): Promise<VerdictLicence>
  LicenceActiver(texte: string): Promise<VerdictLicence>
  Outils(): Promise<VueOutil[]>
  Installer(id: string): Promise<Resultat>
  // Lot 19-4.
  VersionApp(): Promise<string>
  VerifierMisesAJour(): Promise<boolean>
  TelechargerInstaller(id: string, version: string, taille: number): Promise<Resultat>
  RelierBrowse(): Promise<boolean>
  Supprimer(id: string): Promise<Resultat>
  UtiliserMaCopie(id: string): Promise<Resultat>
  OuvrirDossier(id: string): Promise<Resultat>
  ConfirmerLiaison(id: string): Promise<void>
  Journal(): Promise<string[]>
  Licences(): Promise<LicenceOutil[]>
  // Lot 19-6.
  ApplisChoisies(): Promise<EtatChoix>
  InstallerApplisChoisies(): Promise<ResultatChoix>
}

interface RuntimeWails {
  EventsOn(nom: string, rappel: (donnees: unknown) => void): void
  BrowserOpenURL?(adresse: string): void
}

function bindings(): Bindings | null {
  const w = window as unknown as { go?: { main?: { App?: Bindings } } }
  return w.go?.main?.App ?? null
}

function runtimeWails(): RuntimeWails | null {
  const w = window as unknown as { runtime?: RuntimeWails }
  return w.runtime ?? null
}

const resultatVide = (id: string): Resultat => ({
  id,
  ok: false,
  etat: 'probleme',
  message: "Cette fenêtre n'est pas reliée à l'appli. Ouvre MarexGen-Tools depuis son fichier.",
})

const verdictInconnu = (): VerdictLicence => ({
  etat: 'invalide',
  message: "Cette licence n'est pas valable. Demande-en une autre.",
  type: '',
  fin: '',
  numero_pc: '',
  peut_travailler: false,
})

export const pont = {
  async licenceEtat(): Promise<VerdictLicence> {
    try {
      return (await bindings()?.LicenceEtat()) ?? verdictInconnu()
    } catch {
      return verdictInconnu()
    }
  },
  async licenceActiver(texte: string): Promise<VerdictLicence> {
    try {
      return (await bindings()?.LicenceActiver(texte)) ?? verdictInconnu()
    } catch {
      return verdictInconnu()
    }
  },
  async outils(): Promise<VueOutil[]> {
    return (await bindings()?.Outils()) ?? []
  },
  async installer(id: string): Promise<Resultat> {
    return (await bindings()?.Installer(id)) ?? resultatVide(id)
  },
  // Lot 19-4 : version affichée, vérification silencieuse à
  // l'ouverture (pas d'internet : false, silence), téléchargement
  // d'un paquet absent ou d'une mise à jour. version/taille sont ce
  // que la carte montrait au clic.
  async versionApp(): Promise<string> {
    try {
      return (await bindings()?.VersionApp?.()) ?? ''
    } catch {
      return ''
    }
  },
  async verifierMisesAJour(): Promise<boolean> {
    try {
      return (await bindings()?.VerifierMisesAJour?.()) ?? false
    } catch {
      return false
    }
  },
  async telechargerInstaller(id: string, version: string, taille: number): Promise<Resultat> {
    return (await bindings()?.TelechargerInstaller?.(id, version, taille)) ?? resultatVide(id)
  },
  async supprimer(id: string): Promise<Resultat> {
    return (await bindings()?.Supprimer(id)) ?? resultatVide(id)
  },
  async utiliserMaCopie(id: string): Promise<Resultat> {
    return (await bindings()?.UtiliserMaCopie(id)) ?? resultatVide(id)
  },
  async ouvrirDossier(id: string): Promise<Resultat> {
    return (await bindings()?.OuvrirDossier(id)) ?? resultatVide(id)
  },
  async relierBrowse(): Promise<boolean> {
    return (await bindings()?.RelierBrowse()) ?? false
  },
  async confirmerLiaison(id: string): Promise<void> {
    await bindings()?.ConfirmerLiaison(id)
  },
  async journal(): Promise<string[]> {
    return (await bindings()?.Journal()) ?? []
  },
  async licences(): Promise<LicenceOutil[]> {
    return (await bindings()?.Licences()) ?? []
  },
  // Lot 19-6 : applis choisies dans l'installateur. État relu dans
  // le fichier de choix ; l'installation ne repose pas la question
  // (déjà dit oui), et le Go refuse sans licence valable.
  async applisChoisies(): Promise<EtatChoix> {
    try {
      return (await bindings()?.ApplisChoisies?.()) ?? etatChoixVide
    } catch {
      return etatChoixVide
    }
  },
  async installerApplisChoisies(): Promise<ResultatChoix> {
    return (
      (await bindings()?.InstallerApplisChoisies?.()) ?? {
        total: 0,
        faites: 0,
        restantes: [],
        resultats: [],
        message: '',
      }
    )
  },
  // Événement { id, pourcent, etape } ; pourcent -1 = inconnu.
  surProgression(rappel: (progression: Progression) => void): void {
    runtimeWails()?.EventsOn('progression', (donnees) => {
      const d = donnees as { id?: string; pourcent?: number; etape?: string }
      if (typeof d?.id === 'string' && typeof d?.pourcent === 'number') {
        const etape = ETAPES.includes(d.etape as Etape) ? (d.etape as Etape) : ''
        rappel({ id: d.id, pourcent: d.pourcent, etape })
      }
    })
  },
  // Dans le navigateur de la personne, jamais dans la fenêtre de l'appli.
  ouvrirPage(adresse: string): void {
    if (adresse.startsWith('https://')) runtimeWails()?.BrowserOpenURL?.(adresse)
  },
  surJournal(rappel: (ligne: string) => void): void {
    runtimeWails()?.EventsOn('journal', (donnees) => {
      if (typeof donnees === 'string') rappel(donnees)
    })
  },
}
