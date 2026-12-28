// Seam testable autour des bindings Wails (window.go.main.App), comme win/.
// Sans fenêtre Wails (tests, navigateur), les appels renvoient un état vide
// propre au lieu de planter.

import type { LicenceOutil, Resultat, VueOutil } from './outils'

interface Bindings {
  Outils(): Promise<VueOutil[]>
  Installer(id: string): Promise<Resultat>
  RelierBrowse(): Promise<boolean>
  Supprimer(id: string): Promise<Resultat>
  UtiliserMaCopie(id: string): Promise<Resultat>
  OuvrirDossier(id: string): Promise<Resultat>
  ConfirmerLiaison(id: string): Promise<void>
  Journal(): Promise<string[]>
  Licences(): Promise<LicenceOutil[]>
}

interface RuntimeWails {
  EventsOn(nom: string, rappel: (donnees: unknown) => void): void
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

export const pont = {
  async outils(): Promise<VueOutil[]> {
    return (await bindings()?.Outils()) ?? []
  },
  async installer(id: string): Promise<Resultat> {
    return (await bindings()?.Installer(id)) ?? resultatVide(id)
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
  surProgression(rappel: (id: string, pourcent: number) => void): void {
    runtimeWails()?.EventsOn('progression', (donnees) => {
      const d = donnees as { id?: string; pourcent?: number }
      if (typeof d?.id === 'string' && typeof d?.pourcent === 'number') {
        rappel(d.id, d.pourcent)
      }
    })
  },
  surJournal(rappel: (ligne: string) => void): void {
    runtimeWails()?.EventsOn('journal', (donnees) => {
      if (typeof donnees === 'string') rappel(donnees)
    })
  },
}
