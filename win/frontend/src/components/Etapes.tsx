// Étapes visibles (lot 11d) : reconstruites côté frontend depuis le texte
// de la réponse (blocs de code en langue exécutable, même liste que 11c-bis)
// et les sorties rattachées à la dernière étape ouverte (étapes séquentielles
// en mode texte). Une ligne par étape, tail des dernières lignes de sortie,
// clic = code + sortie complète.
import { Fragment, useState } from 'react'
import { app } from '../wails'
import { fermetureFence, ouvertureFence, type Fence } from '../code-montre'
import CodeBloc from './CodeBloc'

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
  langue?: string // lot 16A : coloration du code déplié
  sortie: string
  enCours: boolean
  erreur: string
  phraseAvant?: string // lot 14h : phrase de travail affichée au-dessus de l'étape
}

// ── Lot 14h : phrase de travail (affichage seulement) ───────────────────────
export interface ContextePhraseTravail {
  suiviEtape: boolean
  texteApres: boolean
  arrete?: boolean
}

const MOTS_INTERDITS_PHRASE = [
  'supprim', 'effac', 'risque', 'attention', 'definiti', 'irreversible', 'envoy', 'envoi', 'pay', 'pai',
]

function sansAccents(texte: string): string {
  return texte.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
}

// Règle exacte du brief 14h : texte court (<= 200 car., 1 ou 2 phrases)
// commençant par une tournure de travail, sans chiffre, « ? », gras, chemin de
// fichier, carte, titre, liste, tableau, lien, fence ni mot à risque. Au
// moindre doute, false : le texte reste dans la réponse.
export function estPhraseDeTravail(texte: string, ctx: ContextePhraseTravail): boolean {
  if (!ctx.suiviEtape || !ctx.texteApres || ctx.arrete) return false
  const t = texte.trim()
  if (!t || t.length > 200) return false
  const commence =
    /^je\b/i.test(t) ||
    /^j['’]/i.test(t) ||
    /^(?:d['’]accord|ok|bien|maintenant|ensuite)\s*[,:;.!-]?\s*(?:je\b|j['’])/i.test(t) ||
    /^voyons\b/i.test(t) ||
    /^un instant\b/i.test(t)
  if (!commence) return false
  if (/\d/.test(t) || t.includes('?') || /\*\*|__/.test(t)) return false
  if (/```|:::\s*carte\b/i.test(t)) return false
  if (/^\s{0,3}#{1,6}\s/m.test(t)) return false
  if (/^\s*(?:[-*+]|\d+[.)])\s+/m.test(t)) return false
  if (t.includes('|')) return false
  if (/\[[^\]]*\]\([^)]*\)|<https?:\/\/|https?:\/\//i.test(t)) return false
  if (/(?:[A-Za-z]:[\\/]|(?:^|\s)(?:\.{1,2}\/|~\/|\/)\S+|\b[\w.-]+[\\/][\w.-]+|\b[\w-]+\.(?:py|js|ts|tsx|jsx|json|txt|md|csv|pdf|docx|xlsx|log|ini|cfg|toml|ya?ml|html|css|exe|bat|ps1|sh|zip|png|jpe?g|gif|svg)\b)/i.test(t)) return false
  if (/^\s*[>*_#•-]*\s*(?:t[âa]che\s+propos[ée]e|choix)\s*:/im.test(t)) return false
  const norm = sansAccents(t)
  if (MOTS_INTERDITS_PHRASE.some((m) => norm.includes(m))) return false
  const phrases = t.split(/[.!?…]+(?=\s|$)/).map((p) => p.trim()).filter(Boolean)
  return phrases.length >= 1 && phrases.length <= 2
}

// Lot 14l : texte de la réponse tel qu'il est affiché, pour la voix. Le code
// exécuté, ses sorties et les phrases de travail sont dans les étapes : ni lus.
export function texteSansEtapes(contenus: string[]): string {
  const segments = contenus.flatMap((c) => decouperEtapes(c))
    .filter((s) => s.genre === 'etape' || s.contenu.trim())
  const derniere = segments.map((s) => s.genre).lastIndexOf('etape')
  const texteApres = derniere >= 0 && derniere < segments.length - 1
  return segments
    .flatMap((s, i) => {
      if (s.genre !== 'texte') return []
      const travail = i < derniere && estPhraseDeTravail(s.contenu, { suiviEtape: true, texteApres })
      return travail ? [] : [s.contenu]
    })
    .join('\n\n')
}

function domaineDe(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

export function titreEtape(code: string, langue: string): string {
  // Lot 13 : web.py prime sur « # Étape » pour garder le compteur de résultats.
  if (/web\.py/.test(code) && /["']corpus["']|\bcorpus\s+["']/.test(code)) return 'Recherché dans ton corpus externe'
  if (/web\.py/.test(code)) return 'Recherché sur le web'
  const premiere = code.split('\n').find((l) => l.trim()) ?? ''
  const m = /#\s*[ÉE]tape\s*:\s*(.+)/.exec(premiere)
  if (m) return (m[1] ?? '').trim()
  const corpus = /corpus\.py.*?chercher["']?\s*,\s*["']([^"']+)["']|corpus\.py["']?\s+chercher\s+["']([^"']+)["']/.exec(code)
  if (corpus) return `Cherche dans tes documents « ${corpus[1] ?? corpus[2]} »`
  const recherche = /["']chercher["']\s*,\s*["']([^"']+)["']\s*,\s*["'](.+?)["']\s*\]/.exec(code)
  if (recherche && /page\.py/.test(code)) return `Cherche « ${recherche[2]} » sur ${recherche[1]}`
  const url = /https?:\/\/[^\s"')]+/.exec(code)?.[0] ?? ''
  if (url && /(browse|chromium|playwright|navigateur)/i.test(code)) {
    return `Ouvre ${domaineDe(url)} dans le navigateur`
  }
  if (url) return `Lit ${domaineDe(url)}`
  return `Exécute du code (${langue || 'python'})`
}

function causeErreur(sortie: string): string {
  // Texte d'une page web lue : ses mots et ses nombres (« 500 habitants »,
  // « erreur ») ne disent rien de l'étape.
  if (/^Texte, partie \d+ sur \d+ :/m.test(sortie)) return ''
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
  // Lot 17-bis : un bloc ~~~ (code à montrer) et un bloc ``` non exécutable
  // restent du texte jusqu'à leur fermeture — un ```python dedans n'est pas
  // une étape, et <tool_result> y reste du code.
  let fenceTexte: Fence | null = null
  while (i < lignes.length) {
    const ligne = lignes[i] ?? ''
    if (fenceTexte) {
      tampon.push(ligne)
      if (fermetureFence(ligne, fenceTexte)) fenceTexte = null
      i += 1
      continue
    }
    const ouverture = ouvertureFence(ligne)
    const langue = ouverture?.langue ?? ''
    if (ouverture && (ouverture.char === '~' || !LANGUES_EXECUTABLES.has(langue))) {
      fenceTexte = ouverture
      tampon.push(ligne)
      i += 1
    } else if (/^\s*<tool_result>/.test(ligne)) {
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
          langue: '',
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
        if (fermetureFence(lignes[i] ?? '', ouverture)) {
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
          langue,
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
  const nbResultats = /^(\d+) résultat\(s\)\s*$/m.exec(etape.sortie)?.[1]
  const duree = /^Durée : (.+?)\s*$/m.exec(etape.sortie)?.[1]
  const rechercheReussie = Boolean(nbResultats) && /Recherché/.test(etape.titre)
  const titre = rechercheReussie
    ? `${etape.titre} : ${nbResultats} résultat${Number(nbResultats) > 1 ? 's' : ''}${duree ? ` · ${duree}` : ''}`
    : etape.titre
  // Un extrait peut contenir « Error » ou « HTTP 404 » : pas un échec. La ligne
  // « N résultat(s) » manque quand SAM n'imprime que le début de la sortie.
  const resultatsRendus = /^Résultats du corpus pour « /m.test(etape.sortie)
    || (/\b(?:web|corpus)\.py\b/.test(etape.code) && /^\[1\] \S/m.test(etape.sortie))
  const erreur = etape.erreur || (rechercheReussie || resultatsRendus ? '' : causeErreur(etape.sortie))
  const icone = etape.enCours ? '⟳' : erreur ? '✗' : '✓'
  const tail =
    lignesApercu > 0 && etape.sortie
      ? etape.sortie.replace(/\n$/, '').split('\n').slice(-lignesApercu)
      : []
  return (
    <div className="etape" aria-live={etape.enCours ? 'polite' : undefined}>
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
          {etape.code && (
            <CodeBloc source={etape.code} etiquette={etape.langue ?? ''} langue={etape.langue ?? ''} />
          )}
          {etape.sortie && (
            <CodeBloc
              source={etape.sortie.replace(/\n$/, '')}
              etiquette="Sortie"
              texteSimple
              libelleCopie="Copier la sortie"
            />
          )}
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
        <Fragment key={i}>
          {etape.phraseAvant && <div className="etape-phrase">{etape.phraseAvant}</div>}
          <LigneEtape etape={etape} lignesApercu={lignesApercu} />
        </Fragment>
      ))}
    </div>
  )
}

// Lot 14 : rangée « Sources consultées », construite par l'app depuis les
// sorties web.py et les pages browse ouvertes. Aucun lien inventé.
export interface SourceConsultee { titre: string; domaine: string; url: string }

export function sourcesDesEtapes(etapes: Etape[]): SourceConsultee[] {
  const vues = new Set<string>()
  const sources: SourceConsultee[] = []
  const ajouter = (titre: string, url: string) => {
    if (!/^https?:\/\//.test(url) || vues.has(url)) return
    vues.add(url)
    let domaine = ''
    try { domaine = new URL(url).hostname.replace(/^www\./, '') } catch { return }
    sources.push({ titre: titre || domaine, domaine, url })
  }
  // Pendant un tour, toutes les sorties sont rattachées à la dernière étape :
  // dès qu'une étape a lancé web.py, on lit donc les sorties de toutes.
  const recherche = etapes.some((e) => /web\.py/.test(e.code))
  for (const etape of etapes) {
    if (recherche) {
      const lignes = etape.sortie.split(/\r?\n/)
      for (let i = 0; i < lignes.length; i++) {
        const m = /^\[\d+\] (.+?)(?: — ([^\s]+))?$/.exec(lignes[i] ?? '')
        if (!m) continue
        // Titre, extrait (facultatif), URL : lignes indentées de 4 espaces.
        for (const suite of [lignes[i + 1], lignes[i + 2]]) {
          if (!suite?.startsWith('    ')) break
          if (/^\s+https?:\/\/\S+$/.test(suite)) {
            ajouter(m[1] ?? '', suite.trim())
            break
          }
        }
      }
    }
    // Lot 14k-ter : page réellement ouverte par sites.py, lue dans sa sortie.
    if (/sites\.py/.test(etape.code) && !etape.enCours) {
      for (const m of etape.sortie.matchAll(/^\{"tab":.*?"url": "(https?:\/\/[^"]+)", "titre": "([^"]*)"/gm)) {
        ajouter(m[2] ?? '', m[1] ?? '')
      }
    }
    if (/\bbrowse\b/.test(etape.code) && !etape.enCours) {
      for (const brut of etape.code.match(/https?:\/\/[^\s"'`)\]<>\\]+/g) ?? []) {
        const url = brut.replace(/[.,;:]+$/, '')
        // URL à trous (f-string) ou page de résultats d'un moteur : pas une source.
        if (/[{}]/.test(url) || /^https?:\/\/(www\.)?(google|bing|duckduckgo)\.[^/]+\/(search|\?|html)/.test(url)) continue
        ajouter('', url)
      }
    }
  }
  return sources
}

function estLocal(domaine: string): boolean {
  return domaine === 'localhost' || /^\d+\.\d+\.\d+\.\d+$/.test(domaine) ||
    domaine.endsWith('.local') || !domaine.includes('.')
}

// La lettre reste visible tant que le logo n'est pas chargé (ou s'il manque).
function LogoSource({ domaine }: { domaine: string }) {
  const [etat, setEtat] = useState<'attente' | 'charge' | 'absent'>(estLocal(domaine) ? 'absent' : 'attente')
  return (
    <span className="source-logo">
      {etat !== 'charge' && <span className="source-lettre">{domaine.charAt(0).toUpperCase()}</span>}
      {etat !== 'absent' && (
        <img src={`https://${domaine}/favicon.ico`} alt="" loading="lazy"
          referrerPolicy="no-referrer" width={16} height={16}
          onLoad={(e) => setEtat(e.currentTarget.naturalWidth > 1 ? 'charge' : 'absent')}
          onError={() => setEtat('absent')} />
      )}
    </span>
  )
}

// Une pastille par site. Une seule page : le clic l'ouvre ; plusieurs : le
// clic déplie leurs titres sous la rangée.
export function siteDe(url: string): string {
  if (!/^https?:\/\//.test(url)) return ''
  try { return new URL(url).hostname.replace(/^www\./, '') } catch { return '' }
}

// Lot 19-50c : en mode Chat, l'appli dit elle-même d'où vient la réponse.
export function SourcesReponse({ sources }: { sources: { titre: string; url: string }[] }) {
  return (
    <div className="rangee-sources sources-reponse" aria-label="Sources de la réponse">
      <span>Sources</span>
      {sources.map((s, i) => {
        const site = siteDe(s.url)
        const texte = site ? `${site} · ${s.titre}` : s.titre
        return site ? (
          <button key={i} type="button" className="source-pastille" title={`${s.titre}\n${s.url}`}
            onClick={() => void app.OuvrirLien(s.url)}>
            <span className="source-domaine">{texte}</span>
          </button>
        ) : (
          <span key={i} className="source-pastille" title={s.titre}>
            <span className="source-domaine">{texte}</span>
          </span>
        )
      })}
    </div>
  )
}

// Lot 19-52 : l'appli dit elle-même ce que SAM n'a lu nulle part.
export function NonVerifie({ valeurs }: { valeurs: string[] }) {
  return (
    <p className="non-verifie" role="note">
      <strong>Non vérifié :</strong> {valeurs.join(', ')}. Aucune preuve trouvée, contrôle avant de t’en servir.
    </p>
  )
}

export function RangeeSources({ etapes }: { etapes: Etape[] }) {
  const [deplie, setDeplie] = useState(false)
  const [siteOuvert, setSiteOuvert] = useState('')
  const sites = new Map<string, SourceConsultee[]>()
  for (const s of sourcesDesEtapes(etapes)) sites.set(s.domaine, [...(sites.get(s.domaine) ?? []), s])
  if (sites.size === 0) return null
  const tous = [...sites]
  const visibles = deplie ? tous : tous.slice(0, 6)
  const pages = sites.get(siteOuvert) ?? []
  return (
    <div className="rangee-sources" aria-label="Sources consultées">
      {visibles.map(([domaine, liste]) => (
        <button key={domaine} type="button" className="source-pastille"
          title={liste.map((s) => s.titre).join('\n')}
          aria-expanded={liste.length > 1 ? siteOuvert === domaine : undefined}
          onClick={() => {
            if (liste.length === 1 && liste[0]) void app.OuvrirLien(liste[0].url)
            else setSiteOuvert((avant) => (avant === domaine ? '' : domaine))
          }}>
          <LogoSource domaine={domaine} />
          <span className="source-domaine">{domaine}</span>
          {liste.length > 1 && <span className="source-nombre">{liste.length}</span>}
        </button>
      ))}
      {!deplie && tous.length > 6 && (
        <button type="button" className="source-pastille source-plus" aria-label="Voir toutes les sources"
          onClick={() => setDeplie(true)}>
          +{tous.length - 6}
        </button>
      )}
      {pages.length > 0 && (
        <div className="source-pages">
          {pages.map((s) => (
            <button key={s.url} type="button" title={s.url} onClick={() => void app.OuvrirLien(s.url)}>
              {s.titre}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
