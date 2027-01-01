// Lot 17 : actualités — types miroirs du moteur Go (win/actualites) et
// logique d'écran pure (onglets, sous-filtres, ordre « Tout », temps
// relatif, pastille). Aucun modèle appelé pour afficher : tout vient des
// flux relevés par Go, images servies en local avec jeton.

export interface ArticleActu {
  id: string
  titre: string
  description?: string
  url: string
  sourceId: string
  source: string
  sujet: string
  sousSujet?: string
  date: string // RFC 3339
  aussiSur?: string[]
  ouvert?: boolean
  en?: boolean
  image?: string // adresse locale à jeton (jamais distante)
}

export interface SourceActu {
  blog?: boolean
  id: string
  nom: string
  url: string
  sujet: string
  sousSujet?: string
  manuel?: boolean
  actif: boolean
  en?: boolean
  logo?: string // adresse locale à jeton
  enPanne?: boolean
  raisonPanne?: string // lot 17-bis : raison courte (403, délai dépassé…)
  dernierSucces?: string
  dernierArticle?: string
}

export interface SegmentLecture {
  texte: string; lien?: string; fort?: boolean; italique?: boolean; code?: boolean
}
export interface BlocLecture {
  type: string
  texte?: string
  niveau?: number
  segments?: SegmentLecture[]
  elements?: SegmentLecture[][]
  numerotee?: boolean
  lignes?: string[][]
  imageId?: string
  alt?: string
}
export interface ArticleLecture {
  id: string
  titre: string
  source: string
  auteur?: string
  date: string
  url: string
  description?: string
  image?: string
  en?: boolean
  langue?: string
  statut: string
  message?: string
  tempsMinutes?: number
  blocs: BlocLecture[]
  traduction?: BlocLecture[]
  traductionJusqua?: number
}
export interface ReglagesLecture {
  garderCorpus: boolean
  demandeCorpus?: boolean
  corpusNombre?: number
  corpusTaille?: number
  rappelSoir: boolean
  rappelHeure?: string
  liensEnAttente?: number
  joursEnAttente?: number
}
export interface EntreeLien {
  url: string; titre: string; source: string; sujet?: string; langue?: string
  publie?: string; ouvert: string; texte: string; description?: string; envoye?: boolean
}
export interface JourLiens {
  jour: string; libelle: string; nombre: number; envoye: boolean; entrees: EntreeLien[]
}

export interface EtatActu {
  actif: boolean
  articles: ArticleActu[]
  sources: SourceActu[]
  nouveautes: number
  dernierReleve?: string
  enCours: boolean
  verrouille?: boolean
  reglagesLecture?: ReglagesLecture
}

export const ETAT_ACTU_VIDE: EtatActu = {
  actif: true,
  articles: [],
  sources: [],
  nouveautes: 0,
  enCours: false,
}

// Onglets de l'écran, dans l'ordre du brief.
export const ONGLETS: Array<{ id: string; nom: string }> = [
  { id: 'tout', nom: 'Tout' },
  { id: 'blogs', nom: 'Blogs' },
  { id: 'tech', nom: 'Tech' },
  { id: 'sciences', nom: 'Sciences et R&D' },
  { id: 'sport', nom: 'Sport' },
  { id: 'ci-afrique', nom: "Côte d'Ivoire et Afrique" },
  { id: 'monde-eco', nom: 'Monde et économie' },
  { id: 'copieurs', nom: 'Copieurs et imprimantes' },
]

// Sous-filtres en petites pastilles, par onglet.
export const SOUS_FILTRES: Record<string, Array<{ id: string; nom: string }>> = {
  tech: [
    { id: 'ia', nom: 'IA' },
    { id: 'securite', nom: 'Sécurité' },
    { id: 'people-tech', nom: 'People tech' },
  ],
  sport: [
    { id: 'foot', nom: 'Foot' },
    { id: 'basket', nom: 'Basket' },
  ],
  'monde-eco': [{ id: 'energies', nom: 'Énergies' }],
}

export const LIBELLES_SUJET: Record<string, string> = {
  tech: 'Tech',
  sciences: 'Sciences et R&D',
  sport: 'Sport',
  'ci-afrique': "Côte d'Ivoire et Afrique",
  'monde-eco': 'Monde et économie',
  copieurs: 'Copieurs et imprimantes',
  ia: 'IA',
  securite: 'Sécurité',
  'people-tech': 'People tech',
  foot: 'Foot',
  basket: 'Basket',
  energies: 'Énergies',
  blogs: 'Blogs',
  general: 'Généraliste',
}

// Catégories proposées à l'ajout d'un flux (sujets + sous-sujets).
export const CATEGORIES_AJOUT: Array<{ id: string; nom: string }> = [
  { id: 'tech', nom: 'Tech' },
  { id: 'ia', nom: 'Tech > IA' },
  { id: 'securite', nom: 'Tech > Sécurité' },
  { id: 'people-tech', nom: 'Tech > People tech' },
  { id: 'sciences', nom: 'Sciences et R&D' },
  { id: 'sport', nom: 'Sport' },
  { id: 'foot', nom: 'Sport > Foot' },
  { id: 'basket', nom: 'Sport > Basket' },
  { id: 'ci-afrique', nom: "Côte d'Ivoire et Afrique" },
  { id: 'monde-eco', nom: 'Monde et économie' },
  { id: 'energies', nom: 'Monde et économie > Énergies' },
  { id: 'copieurs', nom: 'Copieurs et imprimantes' },
  { id: 'blogs', nom: 'Blogs' },
]

// Catégories de l'onglet « Blogs », dans l'ordre de l'écran.
export const CATEGORIES_BLOGS = [
  'tech', 'ia', 'sciences', 'sport', 'ci-afrique', 'monde-eco', 'general',
]

// categorieBlog : rangement d'une source ou d'un article dans « Blogs ».
// Un blog aussi suivi dans les actualités (Korben) est rangé par sujet.
export function categorieBlog(x: { sujet: string; sousSujet?: string }): string {
  const c = x.sujet === 'blogs' ? (x.sousSujet ?? '') : x.sujet
  return CATEGORIES_BLOGS.includes(c) ? c : 'general'
}

// filtrerBlogs : articles des blogs allumés, y compris ceux qu'une source
// d'actualités a donnés en premier (« aussi sur »).
export function filtrerBlogs(
  articles: ArticleActu[], sources: SourceActu[], categorie: string | null,
): ArticleActu[] {
  const blogs = sources.filter((s) => s.blog && s.actif)
  const ids = new Set(blogs.map((s) => s.id))
  const noms = new Set(blogs.map((s) => s.nom))
  return articles.filter(
    (a) => (ids.has(a.sourceId) || (a.aussiSur ?? []).some((n) => noms.has(n)))
      && (categorie === null || categorieBlog(a) === categorie),
  )
}

// filtrerArticles : onglet + sous-filtre éventuel (articles déjà triés
// du plus récent au plus ancien par Go).
export function filtrerArticles(
  articles: ArticleActu[],
  onglet: string,
  sousFiltre: string | null,
): ArticleActu[] {
  if (onglet === 'tout') return articles.filter((a) => a.sujet !== 'blogs')
  return articles.filter(
    (a) => a.sujet === onglet && (sousFiltre === null || a.sousSujet === sousFiltre),
  )
}

// ordonnerTout : « Tout » — pas plus de 3 articles de suite du même
// sujet, pour qu'un sujet n'écrase pas les autres. L'ordre chronologique
// est conservé au mieux : un article repoussé revient dès qu'un autre
// sujet casse la série.
export function ordonnerTout(articles: ArticleActu[]): ArticleActu[] {
  const sortie: ArticleActu[] = []
  const restants = [...articles]
  let dernierSujet = ''
  let serie = 0
  while (restants.length > 0) {
    let index = restants.findIndex((a) => !(a.sujet === dernierSujet && serie >= 3))
    if (index === -1) index = 0 // plus que ce sujet : on finit la liste
    const [article] = restants.splice(index, 1)
    if (!article) break
    if (article.sujet === dernierSujet) {
      serie++
    } else {
      dernierSujet = article.sujet
      serie = 1
    }
    sortie.push(article)
  }
  return sortie
}

// Recherche : chaque mot doit se trouver dans le titre, le texte ou la
// source, sans tenir compte des accents ni des majuscules.
export function simplifier(texte: string): string {
  return texte.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
}
export function indexerArticles(articles: ArticleActu[]): string[] {
  return articles.map((a) => simplifier(
    [a.titre, a.description, a.source, ...(a.aussiSur ?? [])].filter(Boolean).join(' ')))
}
export function chercherArticles(
  articles: ArticleActu[], index: string[], recherche: string,
): ArticleActu[] {
  const mots = simplifier(recherche).split(/\s+/).filter(Boolean)
  return articles.filter((_, i) => mots.every((m) => index[i]?.includes(m)))
}

// À la une : cinq articles parmi les plus récents de la page, ceux qui ont
// déjà leur photo d'abord. Trop peu d'articles : pas de une.
export const UNE_MIN = 8
export function choisirUne(articles: ArticleActu[]): ArticleActu[] {
  if (articles.length < UNE_MIN) return []
  const recents = articles.slice(0, 12)
  return [...recents.filter((a) => a.image), ...recents.filter((a) => !a.image)].slice(0, 5)
}

// ilYA : « il y a 12 min », « il y a 3 h », « il y a 2 j ».
export function ilYA(dateISO: string, maintenant: number): string {
  const t = Date.parse(dateISO)
  if (!Number.isFinite(t)) return ''
  const secondes = Math.max(0, Math.floor((maintenant - t) / 1000))
  if (secondes < 60) return "à l'instant"
  const minutes = Math.floor(secondes / 60)
  if (minutes < 60) return `il y a ${minutes} min`
  const heures = Math.floor(minutes / 60)
  if (heures < 24) return `il y a ${heures} h`
  const jours = Math.floor(heures / 24)
  return `il y a ${jours} j`
}

// heureMiseAJour : « Mis à jour à 17:20 » (heure locale).
export function heureMiseAJour(dateISO: string | undefined): string {
  if (!dateISO) return ''
  const t = new Date(dateISO)
  if (Number.isNaN(t.getTime())) return ''
  const hh = String(t.getHours()).padStart(2, '0')
  const mm = String(t.getMinutes()).padStart(2, '0')
  return `Mis à jour à ${hh}:${mm}`
}

// textePastille : 99+ au plus, vide si rien.
export function textePastille(n: number): string {
  if (n <= 0) return ''
  return n > 99 ? '99+' : String(n)
}

// compterNouvelles : articles d'un nouvel état absents de l'écran actuel
// (bouton « N nouvelles », la liste ne saute jamais toute seule).
export function compterNouvelles(actuels: ArticleActu[], nouveaux: ArticleActu[]): number {
  const ids = new Set(actuels.map((a) => a.id))
  return nouveaux.filter((a) => !ids.has(a.id)).length
}

// texteResume : message envoyé dans le chat par le chemin normal.
export function texteResume(article: ArticleActu): string {
  return `Résume cet article en 5 points : ${article.titre} ${article.url}`
}

// etatSource : libellé d'état dans Paramètres > Actualités.
export function etatSource(source: SourceActu, maintenant: number): string {
  if (source.enPanne) {
    const raison = source.raisonPanne?.trim()
    return raison ? `ne répond pas — ${raison}` : 'ne répond pas'
  }
  if (source.dernierArticle && !source.dernierArticle.startsWith('0001')) {
    return `OK · dernier article ${ilYA(source.dernierArticle, maintenant)}`
  }
  if (source.dernierSucces && !source.dernierSucces.startsWith('0001')) return 'OK'
  return 'pas encore relevé'
}

// fusionnerEtatActu (corrections 8 et 9) : état reçu pendant que le
// panneau est ouvert. Liste affichée vide → articles affichés
// directement. Sinon, nouveaux articles → seule la liste attend le
// bouton « N nouvelles » ; enCours, dernierReleve et l'état des
// sources suivent tout de suite.
export function fusionnerEtatActu(
  affiche: EtatActu,
  recu: EtatActu,
  panneauOuvert: boolean,
): { affiche: EtatActu; enAttente: EtatActu | null } {
  if (
    panneauOuvert &&
    affiche.articles.length > 0 &&
    compterNouvelles(affiche.articles, recu.articles) > 0
  ) {
    return {
      affiche: {
        ...affiche,
        actif: recu.actif,
        sources: recu.sources,
        dernierReleve: recu.dernierReleve,
        enCours: recu.enCours,
        verrouille: recu.verrouille,
        reglagesLecture: recu.reglagesLecture,
      },
      enAttente: recu,
    }
  }
  return { affiche: recu, enAttente: null }
}
