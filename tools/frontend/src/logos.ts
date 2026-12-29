// Vrais logos des outils, embarqués : src/assets/outils/<id>.svg ou .png.
// Rien n'est chargé depuis internet. Sans logo, la première lettre du nom,
// proprement.
export const IDS_OUTILS = [
  'hex',
  'browse',
  'vlc',
  'filee',
  'ffmpeg',
  'mpc-hc',
  'wordcraft',
  'gridcraft',
  'pdfcraft',
] as const

const fichiers = import.meta.glob<string>('./assets/outils/*.{svg,png}', {
  eager: true,
  query: '?url',
  import: 'default',
})

const parId = new Map<string, string>()
for (const [chemin, url] of Object.entries(fichiers)) {
  const id = chemin.split('/').pop()?.replace(/\.(svg|png)$/, '')
  if (id) parId.set(id, url)
}

// Adresse du logo embarqué, ou null s'il n'est pas encore là.
export function logoPour(id: string): string | null {
  return parId.get(id) ?? null
}

export function logosPresents(): string[] {
  return IDS_OUTILS.filter((id) => parId.has(id))
}

// Repli propre : la première lettre du nom.
export function lettreRepli(nom: string): string {
  return (nom.trim().charAt(0) || '?').toUpperCase()
}
