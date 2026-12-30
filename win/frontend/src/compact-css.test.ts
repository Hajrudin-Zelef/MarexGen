// @vitest-environment node
/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

// Lu sur disque : Vitest vide les imports CSS (même ?raw). cwd = win/frontend.
const chatCss = readFileSync('src/chat.css', 'utf8')

describe('barre de saisie en compact (CSS)', () => {
  it('le compact ne cache plus +, globe, permission, micro ni les pièces jointes', () => {
    for (const classe of ['zone-plus', 'bouton-globe', 'bouton-permission', 'bouton-micro', 'puces']) {
      expect(chatCss).not.toMatch(new RegExp(`\\.ecran-chat\\.compact \\.${classe}\\b`))
    }
  })

  it('saisie adaptative : texte sur sa propre ligne sous 600 px de large', () => {
    expect(chatCss).toMatch(/\.barre-zone \{\s*container-type: inline-size;/)
    const bloc = chatCss.slice(chatCss.indexOf('@container (max-width: 600px)'))
    expect(bloc).toMatch(/\.barre-saisie \{\s*flex-wrap: wrap;/)
    expect(bloc).toMatch(/\.champ-message \{\s*order: -1;\s*flex: 1 1 100%;/)
  })

  it('sélecteur de modèles : 36 px, 13 px, field-sizing, 110–180 px ; .barre-zone select ne l’écrase pas', () => {
    const i = chatCss.indexOf('.select-modele {')
    const base = chatCss.slice(i, chatCss.indexOf('}', i))
    expect(base).toMatch(/height: 36px;/)
    expect(base).toMatch(/font-size: 13px;/)
    expect(base).toMatch(/field-sizing: content;/)
    expect(base).toMatch(/min-width: 110px;/)
    expect(base).toMatch(/max-width: 180px;/)
    // La règle générique .barre-zone select { max-width: 100% } est neutralisée
    // par un sélecteur plus spécifique pour le sélecteur de modèles.
    expect(chatCss).toMatch(/\.barre-zone \.select-modele \{\s*min-width: 110px;\s*max-width: 180px;/)
    // Repli si field-sizing n'est pas reconnu.
    expect(chatCss).toMatch(/@supports not \(field-sizing: content\) \{\s*\.select-modele \{ width: 150px; \}/)
  })

  it('compact : le sélecteur garde sa taille d’avant (11,5 px, auto, 64–200)', () => {
    const j = chatCss.indexOf('.ecran-chat.compact .select-modele')
    const bloc = chatCss.slice(j, chatCss.indexOf('}', j))
    expect(bloc).toMatch(/height: auto;/)
    expect(bloc).toMatch(/font-size: 11\.5px;/)
    expect(bloc).toMatch(/min-width: 64px;/)
    expect(bloc).toMatch(/max-width: 200px;/)
    expect(bloc).toMatch(/field-sizing: auto;/)
  })
})

describe('indicateur de mode au-dessus de la barre (CSS)', () => {
  it('discret : 11,5 px, texte secondaire, sans cadre ni fond, non cliquable', () => {
    const i = chatCss.indexOf('.indicateur-mode {')
    const bloc = chatCss.slice(i, chatCss.indexOf('}', i))
    expect(bloc).toMatch(/font-size: 11\.5px;/)
    expect(bloc).toMatch(/color: var\(--texte-secondaire\);/)
    expect(bloc).toMatch(/pointer-events: none;/)
    expect(bloc).not.toMatch(/background:|border:/)
  })

  it('point et texte au changement prennent la couleur du mode (--perm-*)', () => {
    expect(chatCss).toMatch(/\.indicateur-mode\.lecture \{ --couleur-mode: var\(--perm-plan\); \}/)
    expect(chatCss).toMatch(/\.indicateur-mode\.ecriture \{ --couleur-mode: var\(--perm-build\); \}/)
    expect(chatCss).toMatch(/\.indicateur-mode\.auto \{ --couleur-mode: var\(--perm-auto\); \}/)
    expect(chatCss).toMatch(/\.indicateur-mode \.point-mode \{[^}]*background: var\(--couleur-mode\);/)
    expect(chatCss).toMatch(/\.indicateur-mode\.en-change \{ color: var\(--couleur-mode\); \}/)
  })

  it('pas d’animation si prefers-reduced-motion', () => {
    expect(chatCss).toMatch(/@media \(prefers-reduced-motion: reduce\) \{\s*\.indicateur-mode \{ transition: none; \}/)
  })
})

describe('lot 14h : accueil en cartes et ligne de mode', () => {
  it('grille 2×2, une colonne sous 520 px, compact = titre seul', () => {
    expect(chatCss).toMatch(/\.grille-cartes \{\s*display: grid;\s*grid-template-columns: repeat\(2, minmax\(0, 1fr\)\);/)
    expect(chatCss).toMatch(/@media \(max-width: 520px\) \{\s*\.grille-cartes \{\s*grid-template-columns: 1fr;/)
    expect(chatCss).toMatch(/\.ecran-chat\.compact \.carte-raccourci \.carte-detail \{\s*display: none;/)
  })

  it('Chat | Agent sur la ligne du mode, indicateur toujours non cliquable', () => {
    expect(chatCss).toMatch(/\.ligne-mode \{[^}]*display: flex;[^}]*justify-content: space-between;/)
    expect(chatCss).toMatch(/\.indicateur-mode \{[^}]*pointer-events: none;/)
    expect(chatCss).toMatch(/\.modes-barre \{[^}]*justify-content: flex-end;/)
    // plus de boutons sous la barre de l'accueil (margin-top: 10px retiré)
    expect(chatCss).not.toMatch(/\.modes-barre \{[^}]*margin-top: 10px;/)
  })

  it('session active : fond léger + titre en gras (plus de barre à gauche)', () => {
    const i = chatCss.indexOf('.session-item.actif {')
    const bloc = chatCss.slice(i, chatCss.indexOf('}', i))
    expect(bloc).toMatch(/background: color-mix\(in srgb, var\(--accent\) 10%, transparent\);/)
    expect(bloc).not.toMatch(/inset/)
    expect(chatCss).toMatch(/\.session-item\.actif \.session-titre \{\s*font-weight: 700;/)
  })
})

describe('lot 14j-1 : bouton ↓ hors des zones cliquables et chargement direct', () => {
  it('le bouton retour en bas est dans son propre espace (jamais superposé)', () => {
    expect(chatCss).toMatch(/\.zone-bouton-bas \{\s*flex: 0 0 auto;\s*display: flex;\s*justify-content: center;/)
    expect(chatCss).toMatch(/\.zone-bouton-bas \.bouton-bas \{\s*position: static;/)
  })
  it('Chargement de la page… a une animation discrète coupée si mouvement réduit', () => {
    expect(chatCss).toMatch(/\.direct-chargement \{/)
    expect(chatCss).toMatch(/@media \(prefers-reduced-motion: reduce\) \{\s*\.direct-chargement-points \{ animation: none; \}/)
  })
})

describe('lot 14k : lecteurs média en compact', () => {
  it('vidéo et YouTube gardent les proportions, largeur pleine et hauteur bornée', () => {
    expect(chatCss).toMatch(/\.lecteur-video-cadre \{[^}]*aspect-ratio: 16 \/ 9;[^}]*max-height: min\(428px, 60vh\);/s)
    expect(chatCss).toMatch(/\.lecteur-video-element \{[^}]*object-fit: contain;/s)
    expect(chatCss).toMatch(/\.ecran-chat\.compact \.lecteur-media,\s*\.ecran-chat\.compact \.youtube-carte \{[^}]*max-width: 100%;[^}]*width: 100%;/s)
    expect(chatCss).toMatch(/\.ecran-chat\.compact \.lecteur-video-cadre,[^}]*max-height: 240px;/s)
    expect(chatCss).toMatch(/\.lecteur-audio-corps \{[^}]*flex-direction: column;/s)
  })
})
