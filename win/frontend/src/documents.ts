// Lot 18-2 (patch A) : logique pure du volet Documents — lecture/écriture
// des champs par chemin (« client.nom »), totaux du devis en direct
// (mêmes règles que le code Python : arrondi au franc, remise, TVA),
// champs obligatoires vides, opérations sur les lignes de tableau.
// Le formulaire est construit depuis le modèle (documents.py
// « formulaire ») : un champ ajouté dans l'éditeur A4 apparaît ici sans
// code en plus.

export type Donnees = Record<string, any>

// Lot 18-6 : les 11 types du volet (5 d'origine + contrats, devis de
// contrat, planning, relevé, fiche technique). Le formulaire reste
// construit depuis le
// modèle backend : seuls le nom, l'Excel et l'état contrat sont ici.
export const TYPES_DOCUMENTS: Array<[string, string]> = [
  ['devis', 'Devis'],
  ['intervention', "Fiche d'intervention"],
  ['rapport', 'Rapport hebdomadaire'],
  ['reunion', 'Compte rendu de réunion'],
  ['visite', 'Rapport de visite'],
  ['contrat_maintenance', 'Contrat de maintenance'],
  ['contrat_location', 'Contrat de location'],
  ['devis_contrat', 'Devis de contrat'],
  ['planning', 'Planning annuel'],
  ['releve', 'Relevé de compteur'],
  ['fiche_technique', 'Fiche technique'],
]

export function estContrat(type: string): boolean {
  return type === 'contrat_maintenance' || type === 'contrat_location'
}

// Excel en plus de Word/PDF : devis, devis de contrat et planning.
export function excelDisponible(type: string): boolean {
  return type === 'devis' || type === 'devis_contrat' || type === 'planning'
}

export interface OptionChamp {
  valeur: string
  libelle: string
}

// Options d'un champ « choix » : chaînes ou { valeur, libelle }.
export function optionsChamp(brut: any): OptionChamp[] {
  if (!Array.isArray(brut)) return []
  return brut
    .map((o) =>
      typeof o === 'string'
        ? { valeur: o, libelle: o }
        : o && typeof o === 'object'
          ? {
              valeur: String(o.valeur ?? o.cle ?? o.id ?? ''),
              libelle: String(o.libelle ?? o.nom ?? o.valeur ?? ''),
            }
          : null,
    )
    .filter((o): o is OptionChamp => Boolean(o && o.valeur))
}

export interface ChampFormulaire {
  cle: string
  libelle: string
  genre:
    | 'texte' | 'texte_long' | 'date' | 'heure' | 'nombre' | 'liste'
    | 'choix' | 'case'
  obligatoire: boolean
  options?: any
  multiple?: boolean
}

export interface ColonneFormulaire {
  cle: string
  libelle: string
  genre: 'texte' | 'nombre' | 'case' | 'calcule' | 'date' | 'choix'
  options?: any
}

export interface TableauFormulaire {
  cle: string
  libelle: string
  colonnes: ColonneFormulaire[]
  obligatoire: boolean
}

export interface SchemaFormulaire {
  type: string
  nom: string
  champs: ChampFormulaire[]
  tableaux: TableauFormulaire[]
}

export function lireChemin(donnees: Donnees, chemin: string): any {
  let courant: any = donnees
  for (const morceau of chemin.split('.')) {
    if (!courant || typeof courant !== 'object') return undefined
    courant = courant[morceau]
  }
  return courant
}

export function ecrireChemin(
  donnees: Donnees,
  chemin: string,
  valeur: any,
): Donnees {
  const morceaux = chemin.split('.')
  const copie: Donnees = { ...donnees }
  let courant: Donnees = copie
  for (const morceau of morceaux.slice(0, -1)) {
    courant[morceau] = { ...(courant[morceau] ?? {}) }
    courant = courant[morceau]
  }
  courant[morceaux[morceaux.length - 1] as string] = valeur
  return copie
}

function nombre(valeur: any): number | null {
  if (valeur === null || valeur === undefined || valeur === '') return null
  const n = Number(String(valeur).replace(/\s/g, '').replace(',', '.'))
  return Number.isFinite(n) ? n : null
}

export function arrondirFranc(n: number): number {
  return Math.floor(n + 0.5)
}

export interface TotauxDevis {
  lignes: Array<number | null>
  totalHt: number
  montantTva: number
  totalTtc: number
  tvaPct: number
  complet: boolean
}

// Mêmes règles que calculer_devis (Python) : prix arrondi au franc
// d'abord, remise % ou francs, total de ligne arrondi, TVA sur le total.
// Devis de contrat (18-5 A) : total de ligne = visites par an × quantité
// × prix unitaire HT (avecVisites).
export function totauxDevis(
  donnees: Donnees,
  avecVisites = false,
): TotauxDevis {
  const lignesBrutes: any[] = Array.isArray(donnees.lignes)
    ? donnees.lignes
    : []
  const tvaPct = nombre(donnees.tva_pct) ?? 18
  let totalHt = 0
  let complet = lignesBrutes.length > 0
  const lignes = lignesBrutes.map((ligne) => {
    const qte = nombre(ligne?.quantite) ?? 1
    const visites = avecVisites
      ? (nombre(ligne?.visites_par_an ?? ligne?.visites) ?? 1)
      : 1
    const puBrut = nombre(ligne?.prix_unitaire)
    if (puBrut === null || qte <= 0 || visites <= 0) {
      complet = false
      return null
    }
    const pu = arrondirFranc(puBrut)
    const brut = visites * qte * pu
    let net = brut
    const remisePct = nombre(ligne?.remise_pct)
    const remise = nombre(ligne?.remise)
    if (remisePct !== null) net = (brut * (100 - remisePct)) / 100
    else if (remise !== null) net = brut - remise
    const total = arrondirFranc(net)
    totalHt += total
    return total
  })
  const montantTva = arrondirFranc((totalHt * tvaPct) / 100)
  return {
    lignes,
    totalHt,
    montantTva,
    totalTtc: totalHt + montantTva,
    tvaPct,
    complet,
  }
}

export function formaterMontant(n: number): string {
  const signe = n < 0 ? '-' : ''
  const chiffres = String(Math.abs(Math.round(n)))
  const groupes: string[] = []
  let reste = chiffres
  while (reste) {
    groupes.unshift(reste.slice(-3))
    reste = reste.slice(0, -3)
  }
  return signe + groupes.join(' ')
}

// Champs obligatoires vides, dans l'ordre du formulaire (clic pour y
// aller). Mêmes règles que valider_donnees côté Python.
export function champsManquants(
  schema: SchemaFormulaire,
  donnees: Donnees,
): Array<{ cle: string; libelle: string }> {
  const manquants: Array<{ cle: string; libelle: string }> = []
  for (const champ of schema.champs) {
    if (!champ.obligatoire) continue
    const valeur = lireChemin(donnees, champ.cle)
    const vide =
      valeur === undefined ||
      valeur === null ||
      (typeof valeur === 'string' && !valeur.trim()) ||
      (Array.isArray(valeur) && !valeur.some((v) => String(v ?? '').trim()))
    if (vide) manquants.push({ cle: champ.cle, libelle: champ.libelle })
  }
  for (const tableau of schema.tableaux) {
    const lignes: any[] = Array.isArray(donnees[tableau.cle])
      ? donnees[tableau.cle]
      : []
    // Une ligne laissée vide n'est pas imprimée : elle ne compte pas.
    const remplies = lignes.filter((l) =>
      Object.entries(l ?? {}).some(
        ([cle, v]) =>
          typeof v !== 'boolean' &&
          !(tableau.cle === 'lignes' && cle === 'quantite') &&
          String(v ?? '').trim() !== '',
      ),
    )
    const detaillees =
      (schema.type === 'devis' || schema.type === 'devis_contrat') &&
      tableau.cle === 'lignes'
    if (
      tableau.obligatoire &&
      remplies.length === 0 &&
      !(detaillees && lignes.length > 0)
    ) {
      manquants.push({ cle: tableau.cle, libelle: tableau.libelle })
    }
    if (detaillees) {
      lignes.forEach((ligne, i) => {
        if (remplies.length > 0 && !remplies.includes(ligne)) return
        if (!String(ligne?.designation ?? '').trim()) {
          manquants.push({
            cle: `lignes.${i}.designation`,
            libelle: `Désignation de la ligne ${i + 1}`,
          })
        } else if (
          ligne?.prix_unitaire === undefined ||
          ligne?.prix_unitaire === null ||
          ligne?.prix_unitaire === ''
        ) {
          manquants.push({
            cle: `lignes.${i}.prix_unitaire`,
            libelle: `Prix unitaire de la ligne ${i + 1}`,
          })
        }
      })
    }
  }
  return manquants
}

// ── lignes de tableau : ajouter, retirer, déplacer, copier ─────────────────
export type OperationLigne =
  | { genre: 'ajouter' }
  | { genre: 'retirer'; index: number }
  | { genre: 'deplacer'; index: number; sens: -1 | 1 }
  | { genre: 'copier'; index: number }

export function appliquerOperationLigne(
  lignes: any[],
  operation: OperationLigne,
  ligneVide: () => any,
): any[] {
  const copie = [...lignes]
  switch (operation.genre) {
    case 'ajouter':
      copie.push(ligneVide())
      return copie
    case 'retirer':
      copie.splice(operation.index, 1)
      return copie
    case 'copier': {
      const source = copie[operation.index]
      if (source !== undefined) {
        copie.splice(operation.index + 1, 0, JSON.parse(JSON.stringify(source)))
      }
      return copie
    }
    case 'deplacer': {
      const cible = operation.index + operation.sens
      if (cible < 0 || cible >= copie.length) return copie
      const [ligne] = copie.splice(operation.index, 1)
      copie.splice(cible, 0, ligne)
      return copie
    }
  }
}

export function ligneVideTableau(tableau: TableauFormulaire): Donnees {
  const ligne: Donnees = {}
  for (const colonne of tableau.colonnes) {
    if (colonne.genre === 'case') ligne[colonne.cle] = false
    else if (colonne.genre !== 'calcule') ligne[colonne.cle] = ''
  }
  if (tableau.cle === 'lignes') ligne.quantite = 1
  return ligne
}

// Données de départ d'un nouveau document (date du jour, une ligne).
export function donneesNouvelles(
  type: string,
  schema: SchemaFormulaire,
  aujourdhui: string,
): Donnees {
  const donnees: Donnees = {}
  for (const champ of schema.champs) {
    if (champ.genre === 'date' && champ.obligatoire) {
      donnees[champ.cle] = aujourdhui
    }
    if (champ.cle === 'tva_pct') donnees.tva_pct = 18
    if (champ.cle === 'validite_jours') donnees.validite_jours = 15
  }
  if (type === 'rapport') {
    donnees.semaine_debut = aujourdhui
  }
  for (const tableau of schema.tableaux) {
    donnees[tableau.cle] = [ligneVideTableau(tableau)]
  }
  return donnees
}

// ── Demander à SAM : texte proposé montré avant acceptation ────────────────
// SAM répond avec un bloc :::proposition-document … ::: ; le volet le
// montre, l'utilisateur accepte ou refuse — jamais de remplacement sans
// accord. Le bloc est masqué dans le chat.
const MOTIF_PROPOSITION = /:::proposition-document\s*\n([\s\S]*?)\n:::/

export function extrairePropositionDocument(texte: string): string | null {
  const m = MOTIF_PROPOSITION.exec(texte)
  const proposition = m?.[1]?.trim()
  return proposition ? proposition.slice(0, 8000) : null
}

export function masquerPropositionDocument(texte: string): string {
  return texte.replace(/:::proposition-document\s*\n[\s\S]*?\n:::/g, '').trimEnd()
}

export function demandeSamPourChamp(
  nomType: string,
  libelleChamp: string,
  valeurActuelle: string,
  contexte: string,
): string {
  const action = valeurActuelle.trim()
    ? `Reformule ce texte du champ « ${libelleChamp} »`
    : `Complète le champ « ${libelleChamp} »`
  return (
    `${action} de mon document (${nomType}). ` +
    (valeurActuelle.trim() ? `Texte actuel : « ${valeurActuelle.trim()} ». ` : '') +
    (contexte ? `Contexte du document : ${contexte}. ` : '') +
    "N'invente ni prix, ni date, ni nom, ni numéro de série. " +
    'Réponds avec le texte proposé seul, entre :::proposition-document ' +
    'et ::: sur des lignes séparées, sans autre commentaire.'
  )
}

// ── Lot 18-1 B : éditeur de modèles A4 (logique pure) ───────────────────────
// Mêmes formes que src/documents.py : valider_blocs / valider_theme /
// valider_modele. Le candidat édité ici n'est appliqué qu'au « Valider »
// (commande modeles-valider) ; rien n'est recodé côté moteur.

export interface ChampBloc {
  cle?: string
  libelle?: string
  largeur?: number | 'pleine'
  alignement?: 'gauche' | 'centre' | 'droite'
  format?: string
  lignes?: string[]
}

export interface BlocModele {
  id: string
  genre: string
  titre?: string
  visible: boolean
  largeur: 'pleine' | 'demi'
  alignement: 'gauche' | 'centre' | 'droite'
  source?: string
  champs?: ChampBloc[]
  lignes_vierges?: number
  options?: Record<string, any>
}

export interface ThemeModele {
  couleur_principale: string
  couleur_vive: string
  fond_encadre: string
  couleur_texte: string
  police: string
  taille: number
  marges: number
}

export interface LogoModele {
  present: boolean
  nom?: string
  taille_mm: number
  place: 'gauche' | 'centre' | 'droite'
}

// Le candidat complet tenu par l'éditeur (et gardé en brouillon).
export interface CandidatModele {
  blocs: BlocModele[]
  theme: ThemeModele
  // true : couleurs/police/marges/logo seulement pour ce modèle ;
  // false : pour tous les modèles.
  seulementCeModele: boolean
  logo: LogoModele
}

export const THEME_DEFAUT_EDITEUR: ThemeModele = {
  couleur_principale: '#0e5a78',
  couleur_vive: '#8aa5ae',
  fond_encadre: '#eef4f7',
  couleur_texte: '#1f2a30',
  police: 'Arial',
  taille: 10.5,
  marges: 15,
}

export const POLICES_EDITEUR = ['Arial', 'Calibri', 'Times New Roman', 'Georgia']

// L'en-tête reste en haut, le pied en bas : jamais déplacés au milieu.
export function blocFixe(bloc: BlocModele): boolean {
  return bloc.genre === 'entete' || bloc.genre === 'pied'
}

// Bornes d'insertion dans la liste des blocs : après l'en-tête,
// avant le pied de page.
export function bornesInsertion(blocs: BlocModele[]): { min: number; max: number } {
  let min = 0
  let max = blocs.length
  blocs.forEach((b, i) => {
    if (b.genre === 'entete') min = Math.max(min, i + 1)
    if (b.genre === 'pied') max = Math.min(max, i)
  })
  return { min, max: Math.max(min, max) }
}

// Déplace un bloc vers un index d'insertion (avant retrait), borné par
// l'en-tête et le pied. Retourne la même liste si rien ne bouge.
export function deplacerBloc(
  blocs: BlocModele[],
  id: string,
  indexInsertion: number,
): BlocModele[] {
  const de = blocs.findIndex((b) => b.id === id)
  if (de < 0 || blocFixe(blocs[de] as BlocModele)) return blocs
  const { min, max } = bornesInsertion(blocs)
  const cible = Math.min(max, Math.max(min, indexInsertion))
  const sans = blocs.filter((_, i) => i !== de)
  const ajuste = cible > de ? cible - 1 : cible
  if (ajuste === de) return blocs
  const copie = [...sans]
  copie.splice(ajuste, 0, blocs[de] as BlocModele)
  return copie
}

// Alt + flèche haut/bas : échange avec le voisin déplaçable le plus proche
// (les blocs cachés comptent, l'en-tête et le pied arrêtent le mouvement).
export function deplacerBlocPas(
  blocs: BlocModele[],
  id: string,
  pas: -1 | 1,
): BlocModele[] {
  const de = blocs.findIndex((b) => b.id === id)
  if (de < 0 || blocFixe(blocs[de] as BlocModele)) return blocs
  const { min, max } = bornesInsertion(blocs)
  const cible = de + pas
  if (cible < min || cible >= max) return blocs
  const copie = [...blocs]
  const [bloc] = copie.splice(de, 1)
  copie.splice(cible, 0, bloc as BlocModele)
  return copie
}

// Cases de signature : le rôle (la nôtre / une autre) est fixé avant de
// changer le titre. Renommer « Client » en « Le directeur » ne doit
// jamais faire passer notre signature dans cette case.
const CASE_AUTRE =
  /client|bon pour accord|direction|vu par|destinataire|ma[iî]tre d.ouvrage|re[cç]u par|r[eé]ceptionn/i
export function renommerCaseSignature(
  champs: ChampBloc[],
  rang: number,
  libelle: string,
): ChampBloc[] {
  return champs.map((c, i) => {
    const autre =
      c.cle === 'autre' ||
      (c.cle !== 'nous' &&
        CASE_AUTRE.test([c.libelle ?? '', ...(c.lignes ?? [])].join(' ')))
    return {
      ...c,
      cle: autre ? 'autre' : 'nous',
      ...(i === rang ? { libelle } : {}),
    }
  })
}

// Même règle que le PDF (_pdf_une_page) : on resserre par paliers jusqu'à
// tenir sur une page A4 ; si rien n'y arrive, mise en page normale (null).
export function choisirCompactage(
  hauteurAuNiveau: (niveau: number) => number,
  hauteurMax: number,
  niveauMax: number,
): number | null {
  for (let niveau = 0; niveau <= niveauMax; niveau++) {
    if (hauteurAuNiveau(niveau) <= hauteurMax) return niveau
  }
  return null
}

export function nouvelIdBloc(blocs: BlocModele[], base: string): string {
  const ids = new Set(blocs.map((b) => b.id))
  let n = 2
  let id = `${base}-copie`
  while (ids.has(id)) id = `${base}-copie-${n++}`
  return id
}

// Contraste WCAG : une couleur illisible est signalée, jamais bloquée.
function luminance(hex: string): number | null {
  const m = /^#([0-9a-fA-F]{6})$/.exec(hex.trim())
  if (!m) return null
  const canaux = [0, 2, 4].map((i) => {
    const v = parseInt((m[1] as string).slice(i, i + 2), 16) / 255
    return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)
  })
  return 0.2126 * (canaux[0] as number) + 0.7152 * (canaux[1] as number) +
    0.0722 * (canaux[2] as number)
}

export function ratioContraste(a: string, b: string): number | null {
  const la = luminance(a)
  const lb = luminance(b)
  if (la === null || lb === null) return null
  const [clair, sombre] = la >= lb ? [la, lb] : [lb, la]
  return (clair + 0.05) / (sombre + 0.05)
}

// Messages d'illisibilité du thème candidat (vide = lisible).
export function alertesLisibilite(theme: ThemeModele): string[] {
  const alertes: string[] = []
  const texteSurBlanc = ratioContraste(theme.couleur_texte, '#ffffff')
  const texteSurFond = ratioContraste(theme.couleur_texte, theme.fond_encadre)
  const principaleSurBlanc = ratioContraste(theme.couleur_principale, '#ffffff')
  const principaleSurFond = ratioContraste(theme.couleur_principale, theme.fond_encadre)
  if ((texteSurBlanc !== null && texteSurBlanc < 4.5) ||
      (texteSurFond !== null && texteSurFond < 4.5)) {
    alertes.push('La couleur du texte risque d’être illisible sur le fond choisi.')
  }
  if ((principaleSurBlanc !== null && principaleSurBlanc < 3) ||
      (principaleSurFond !== null && principaleSurFond < 3)) {
    alertes.push('La couleur principale risque d’être illisible (titres et libellés).')
  }
  return alertes
}

// Cacher les totaux d'un devis : avertissement (les calculs ne changent pas).
export function totauxCaches(type: string, blocs: BlocModele[]): boolean {
  if (type !== 'devis') return false
  const totaux = blocs.find((b) => b.genre === 'totaux')
  return !totaux || !totaux.visible
}

// ── Lot 18-5 A : problèmes de validation renvoyés par le backend ────────────
// Formes acceptées : { erreurs|problemes|validations: [{ champ|cle,
// message|texte, bloquant|niveau }] , avertissements: [texte|{...}],
// erreur: texte }. Un problème bloquant empêche de valider (le brouillon
// reste gardé) ; un avertissement ne bloque rien.
export interface ProblemeValidation {
  champ?: string
  message: string
}

export interface ProblemesValidation {
  bloquants: ProblemeValidation[]
  avertissements: ProblemeValidation[]
}

function problemeDe(brut: any): ProblemeValidation | null {
  if (typeof brut === 'string') {
    return brut.trim() ? { message: brut.trim() } : null
  }
  if (!brut || typeof brut !== 'object') return null
  const message = String(brut.message ?? brut.texte ?? brut.erreur ?? '').trim()
  if (!message) return null
  const champ = brut.champ ?? brut.cle ?? brut.champ_cle
  return {
    message,
    ...(typeof champ === 'string' && champ ? { champ } : {}),
  }
}

function estBloquant(brut: any): boolean {
  if (!brut || typeof brut !== 'object') return true
  if (brut.bloquant === false || brut.avertissement === true) return false
  const niveau = String(brut.niveau ?? brut.gravite ?? '').toLowerCase()
  return niveau !== 'avertissement' && niveau !== 'alerte' && niveau !== 'info'
}

export function lireProblemes(reponse: any): ProblemesValidation {
  const bloquants: ProblemeValidation[] = []
  const avertissements: ProblemeValidation[] = []
  const listes = [reponse?.erreurs, reponse?.problemes, reponse?.validations]
  for (const liste of listes) {
    if (!Array.isArray(liste)) continue
    for (const brut of liste) {
      const p = problemeDe(brut)
      if (!p) continue
      ;(estBloquant(brut) ? bloquants : avertissements).push(p)
    }
  }
  // avertissements_detail : avertissements structurés de l'aperçu
  // (lot 18-6 : photo introuvable ou refusée, dite dès la saisie).
  for (const liste of [reponse?.avertissements,
                       reponse?.avertissements_detail]) {
    if (!Array.isArray(liste)) continue
    for (const brut of liste) {
      const p = problemeDe(brut)
      if (p) avertissements.push(p)
    }
  }
  // Texte simple, seulement s'il n'y a pas déjà le détail structuré.
  if (!bloquants.length && typeof reponse?.erreur === 'string' && reponse.erreur.trim()) {
    bloquants.push({ message: reponse.erreur.trim() })
  }
  const uniques = (l: ProblemeValidation[]) =>
    l.filter(
      (p, i) =>
        l.findIndex((q) => q.message === p.message && q.champ === p.champ) === i,
    )
  return { bloquants: uniques(bloquants), avertissements: uniques(avertissements) }
}

// ── Lot 18-5 A : état d'un contrat (Brouillon / Validé / Signé) ─────────────
export type EtatContrat = 'brouillon' | 'valide' | 'signe'

export const LIBELLES_ETAT_CONTRAT: Record<EtatContrat, string> = {
  brouillon: 'Brouillon',
  valide: 'Validé',
  signe: 'Signé',
}

// Lit l'état où qu'il soit : donnees.etat_contrat / etat, doc de liste,
// résultat de génération. Inconnu ou absent : brouillon.
export function lireEtatContrat(source: any): EtatContrat {
  const brut = String(
    source?.etat_contrat ?? source?.etat ?? source?.donnees?.etat_contrat ??
      source?.donnees?.etat ?? '',
  )
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
  if (brut.startsWith('valid')) return 'valide'
  if (brut.startsWith('sign')) return 'signe'
  return 'brouillon'
}

// ── Lot 18-5 A : relevé de compteur ─────────────────────────────────────────
// Même calcul que le backend : nouveau − ancien ; compteur remplacé ou
// remis à zéro : le nouveau relevé seul ; plus petit sans choix : à choisir.
export interface ReleveCompteur {
  lignes: Array<number | null>
  copies: number
  aChoisir: number[]
}

export function releveCompteur(donnees: Donnees): ReleveCompteur {
  const compteurs: any[] = Array.isArray(donnees.compteurs) ? donnees.compteurs : []
  const aChoisir: number[] = []
  const lignes = compteurs.map((c, i) => {
    const ancien = nombre(c?.ancien)
    const nouveau = nombre(c?.nouveau)
    if (ancien === null || nouveau === null) return null
    if (nouveau >= ancien) return nouveau - ancien
    if (c?.choix_compteur) return nouveau
    aChoisir.push(i)
    return null
  })
  return {
    lignes,
    copies: lignes.reduce<number>((total, l) => total + (l ?? 0), 0),
    aChoisir,
  }
}

// ── Lot 18-5 A : articles de contrat dans l'éditeur de modèles ──────────────
// Un article est un bloc genre « article » à identifiant stable (id du
// bloc, jamais renommé par l'écran). La numérotation suit l'ordre des
// articles visibles ; les renvois écrits {article:<id>} ou
// {annexe:<id>} (ou listés dans options.renvois) vers un article retiré
// sont signalés. Le backend renumérote le texte imprimé.
export function numeroArticle(
  blocs: BlocModele[],
  id: string,
): number | null {
  let numero = 0
  for (const b of blocs) {
    if (b.genre !== 'article' || !b.visible) continue
    numero += 1
    if (b.id === id) return numero
  }
  return null
}

export function nouvelIdArticle(blocs: BlocModele[]): string {
  const ids = new Set(blocs.map((b) => b.id))
  let max = 0
  for (const id of ids) {
    const m = /^article-(\d+)$/.exec(id)
    if (m) max = Math.max(max, Number(m[1]))
  }
  let n = max + 1
  while (ids.has(`article-${n}`)) n += 1
  return `article-${n}`
}

const MOTIF_RENVOI = /\{(article|annexe|renvoi):([A-Za-z0-9_-]+)\}/g

export interface RenvoiCasse {
  blocId: string
  titre: string
  cible: string
}

export function renvoisCasses(blocs: BlocModele[]): RenvoiCasse[] {
  const ids = new Set(blocs.filter((b) => b.visible !== false).map((b) => b.id))
  const casses: RenvoiCasse[] = []
  for (const b of blocs) {
    const cibles = new Set<string>()
    const textes = [
      b.titre ?? '',
      typeof b.options?.texte === 'string' ? b.options.texte : '',
    ]
    for (const texte of textes) {
      for (const m of texte.matchAll(MOTIF_RENVOI)) {
        const cible = m[2] as string
        // Le bloc de {annexe:prix} s'appelle « annexe-prix ».
        cibles.add(
          m[1] === 'annexe' && ids.has(`annexe-${cible}`)
            ? `annexe-${cible}`
            : cible,
        )
      }
    }
    const renvois = b.options?.renvois
    if (Array.isArray(renvois)) {
      for (const r of renvois) {
        const cible =
          typeof r === 'string'
            ? r
            : String(r?.cible ?? r?.cible_id ?? r?.article_id ?? r?.id ?? '')
        if (cible) cibles.add(cible)
      }
    }
    for (const cible of cibles) {
      if (!ids.has(cible)) {
        casses.push({ blocId: b.id, titre: b.titre || b.genre, cible })
      }
    }
  }
  return casses
}
