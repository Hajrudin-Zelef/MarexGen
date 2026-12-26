// Lot 18-2 (patch A) : logique pure du volet Documents — lecture/écriture
// des champs par chemin (« client.nom »), totaux du devis en direct
// (mêmes règles que le code Python : arrondi au franc, remise, TVA),
// champs obligatoires vides, opérations sur les lignes de tableau.
// Le formulaire est construit depuis le modèle (documents.py
// « formulaire ») : un champ ajouté dans l'éditeur A4 apparaît ici sans
// code en plus.

export type Donnees = Record<string, any>

export interface ChampFormulaire {
  cle: string
  libelle: string
  genre: 'texte' | 'texte_long' | 'date' | 'heure' | 'nombre' | 'liste'
  obligatoire: boolean
}

export interface ColonneFormulaire {
  cle: string
  libelle: string
  genre: 'texte' | 'nombre' | 'case' | 'calcule'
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
export function totauxDevis(donnees: Donnees): TotauxDevis {
  const lignesBrutes: any[] = Array.isArray(donnees.lignes)
    ? donnees.lignes
    : []
  const tvaPct = nombre(donnees.tva_pct) ?? 18
  let totalHt = 0
  let complet = lignesBrutes.length > 0
  const lignes = lignesBrutes.map((ligne) => {
    const qte = nombre(ligne?.quantite) ?? 1
    const puBrut = nombre(ligne?.prix_unitaire)
    if (puBrut === null || qte <= 0) {
      complet = false
      return null
    }
    const pu = arrondirFranc(puBrut)
    const brut = qte * pu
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
    const detaillees = schema.type === 'devis' && tableau.cle === 'lignes'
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
