// Étapes visibles (lot 11d) : reconstruites côté frontend depuis le texte
// de la réponse (blocs de code en langue exécutable, même liste que 11c-bis)
// et les sorties rattachées à la dernière étape ouverte (étapes séquentielles
// en mode texte). Une ligne par étape, tail des dernières lignes de sortie,
// clic = code + sortie complète.
import { useState } from 'react'

export const LANGUES_EXECUTABLES = new Set([
  'python', 'py', 'shell', 'bash', 'sh', 'powershell', 'ps1', 'cmd',
  'javascript', 'js', 'node', 'typescript', 'ts', 'ruby', 'php', 'applescript',
])

export function pluriel(n: number, singulier: string, plurielMot: string): string {
  return `${n} ${n > 1 ? plurielMot : singulier}`
}

export interface Etape {
  titre: string
  code: string
  sortie: string
  enCours: boolean
  erreur: string
}

function domaineDe(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

export function titreEtape(code: string, langue: string): string {
  const premiere = code.split('\n').find((l) => l.trim()) ?? ''
  const m = /#\s*[ÉE]tape\s*:\s*(.+)/.exec(premiere)
  if (m) return (m[1] ?? '').trim()
  const corpus = /corpus\.py.*?chercher["']?\s*,\s*["']([^"']+)["']|corpus\.py["']?\s+chercher\s+["']([^"']+)["']/.exec(code)
  if (corpus) return `Cherche dans tes documents « ${corpus[1] ?? corpus[2]} »`
  if (/web\.py/.test(code) && /\bcorpus\b/.test(code)) return 'Recherché dans ton corpus externe'
  if (/web\.py/.test(code)) return 'Recherché sur le web'
  const web = /web\.py["']?\s+(?:chercher\s+)?["']([^"']+)["']/.exec(code)
  if (web) return `Cherche sur le web « ${web[1]} »`
  const url = /https?:\/\/[^\s"')]+/.exec(code)?.[0] ?? ''
  if (url && /(browse|chromium|playwright|navigateur)/i.test(code)) {
    return `Ouvre ${domaineDe(url)} dans le navigateur`
  }
  if (url) return `Lit ${domaineDe(url)}`
  return `Exécute du code (${langue || 'python'})`
}

function causeErreur(sortie: string): string {
  const http = /\b(404|403|500|502|503)\b/.exec(sortie)
  if (/Traceback|Error|Exception|error/i.test(sortie)) {
    const ligne = sortie
      .split('\n')
      .reverse()
      .find((l) => /Error|Exception/.test(l))
    if (ligne) return ligne.trim().slice(0, 80)
  }
  if (http && /(HTTP|status|erreur|error)/i.test(sortie)) return http[1] ?? ''
  return ''
}

// Découpe un texte de réponse en segments texte / étapes (code exécutable).
// Un bloc non fermé (flux) devient une étape en cours.
export function decouperEtapes(
  contenu: string,
): Array<{ genre: 'texte'; contenu: string } | { genre: 'etape'; etape: Etape }> {
  const segments: Array<{ genre: 'texte'; contenu: string } | { genre: 'etape'; etape: Etape }> = []
  const lignes = contenu.split('\n')
  let tampon: string[] = []
  let i = 0
  const pousser = () => {
    if (tampon.length) segments.push({ genre: 'texte', contenu: tampon.join('\n') })
    tampon = []
  }
  let dansFence = false
  while (i < lignes.length) {
    const ouverture = /^```([\w-]+)?\s*$/.exec(lignes[i] ?? '')
    const langue = (ouverture?.[1] ?? '').toLowerCase()
    if (ouverture && !LANGUES_EXECUTABLES.has(langue)) {
      // Fence non exécutable : texte, et <tool_result> y reste du code.
      dansFence = !dansFence
      tampon.push(lignes[i] ?? '')
      i += 1
    } else if (!dansFence && /^\s*<tool_result>/.test(lignes[i] ?? '')) {
      // Lot 11e : résultat d'outil brut → étape repliée, hors du texte.
      pousser()
      const sortie: string[] = []
      let ferme = false
      let reste = (lignes[i] ?? '').replace(/^\s*<tool_result>/, '')
      i += 1
      for (;;) {
        const fin = reste.indexOf('</tool_result>')
        if (fin >= 0) {
          if (reste.slice(0, fin)) sortie.push(reste.slice(0, fin))
          ferme = true
          const apres = reste.slice(fin + '</tool_result>'.length)
          if (apres.trim()) tampon.push(apres)
          break
        }
        sortie.push(reste)
        // Non fermé : on s'arrête à la première ligne vide, pour ne jamais
        // avaler la réponse qui suit.
        if (i >= lignes.length || !(lignes[i] ?? '').trim()) break
        reste = lignes[i] ?? ''
        i += 1
      }
      segments.push({
        genre: 'etape',
        etape: {
          titre: "Résultat d'outil",
          code: '',
          sortie: sortie.join('\n'),
          enCours: !ferme && i >= lignes.length,
          erreur: '',
        },
      })
    } else if (ouverture && LANGUES_EXECUTABLES.has(langue)) {
      pousser()
      const code: string[] = []
      i += 1
      let ferme = false
      while (i < lignes.length) {
        if (/^```\s*$/.test(lignes[i] ?? '')) {
          ferme = true
          i += 1
          break
        }
        code.push(lignes[i] ?? '')
        i += 1
      }
      const texteCode = code.join('\n')
      segments.push({
        genre: 'etape',
        etape: {
          titre: titreEtape(texteCode, langue),
          code: texteCode,
          sortie: '',
          enCours: !ferme && i >= lignes.length,
          erreur: '',
        },
      })
    } else {
      tampon.push(lignes[i] ?? '')
      i += 1
    }
  }
  pousser()
  return segments
}

export function LigneEtape({ etape, lignesApercu }: { etape: Etape; lignesApercu: number }) {
  const [ouvert, setOuvert] = useState(false)
  const nbResultats = /(\d+) résultat\(s\)/.exec(etape.sortie)?.[1]
  const titre =
    nbResultats && /Recherché/.test(etape.titre)
      ? `${etape.titre} : ${nbResultats} résultat${Number(nbResultats) > 1 ? 's' : ''}`
      : etape.titre
  const erreur = etape.erreur || causeErreur(etape.sortie)
  const icone = etape.enCours ? '⟳' : erreur ? '✗' : '✓'
  const tail =
    lignesApercu > 0 && etape.sortie
      ? etape.sortie.replace(/\n$/, '').split('\n').slice(-lignesApercu)
      : []
  return (
    <div className="etape">
      <button
        type="button"
        className="etape-ligne"
        aria-expanded={ouvert}
        onClick={() => setOuvert((o) => !o)}
      >
        <span className={etape.enCours ? 'etape-icone tourne' : 'etape-icone'} aria-hidden="true">
          {icone}
        </span>{' '}
        {titre}
        {etape.enCours ? '…' : ''}
        {erreur && !etape.enCours ? ` — ${erreur}` : ''}
      </button>
      {tail.length > 0 && (
        <div
          className="etape-tail"
          style={{ height: `${lignesApercu * 1.35}em` }}
          aria-hidden="true"
        >
          {tail.map((ligne, i) => (
            <div key={i} className="etape-tail-ligne">
              {ligne.length > 110 ? `${ligne.slice(0, 110)}…` : ligne}
            </div>
          ))}
        </div>
      )}
      {ouvert && (
        <div className="etape-details">
          <pre>
            <code>{etape.code}</code>
          </pre>
          {etape.sortie && <div className="bloc-console">{etape.sortie}</div>}
        </div>
      )}
    </div>
  )
}

export function ListeEtapes({
  etapes,
  lignesApercu,
  repliee,
}: {
  etapes: Etape[]
  lignesApercu: number
  repliee: boolean
}) {
  const [ouvert, setOuvert] = useState(false)
  if (etapes.length === 0) return null
  if (repliee && !ouvert) {
    return (
      <button
        type="button"
        className="etapes-repliees"
        aria-expanded={false}
        onClick={() => setOuvert(true)}
      >
        ▸ {pluriel(etapes.length, 'étape', 'étapes')}
      </button>
    )
  }
  return (
    <div className="etapes">
      {repliee && (
        <button
          type="button"
          className="etapes-repliees"
          aria-expanded={true}
          onClick={() => setOuvert(false)}
        >
          ▾ {pluriel(etapes.length, 'étape', 'étapes')}
        </button>
      )}
      {etapes.map((etape, i) => (
        <LigneEtape key={i} etape={etape} lignesApercu={lignesApercu} />
      ))}
    </div>
  )
}
