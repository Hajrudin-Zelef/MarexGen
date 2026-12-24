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

  it('sélecteur de modèles : 36 px, 13 px, 180–300 px ; .barre-zone select ne l’écrase pas', () => {
    const i = chatCss.indexOf('.select-modele {')
    const base = chatCss.slice(i, chatCss.indexOf('}', i))
    expect(base).toMatch(/height: 36px;/)
    expect(base).toMatch(/font-size: 13px;/)
    expect(base).toMatch(/min-width: 180px;/)
    expect(base).toMatch(/max-width: 300px;/)
    // La règle générique .barre-zone select { max-width: 100% } est neutralisée
    // par un sélecteur plus spécifique pour le sélecteur de modèles.
    expect(chatCss).toMatch(/\.barre-zone \.select-modele \{\s*min-width: 180px;\s*max-width: 300px;/)
  })

  it('compact : le sélecteur garde sa taille d’avant (11,5 px, auto, 64–200)', () => {
    const j = chatCss.indexOf('.ecran-chat.compact .select-modele')
    const bloc = chatCss.slice(j, chatCss.indexOf('}', j))
    expect(bloc).toMatch(/height: auto;/)
    expect(bloc).toMatch(/font-size: 11\.5px;/)
    expect(bloc).toMatch(/min-width: 64px;/)
    expect(bloc).toMatch(/max-width: 200px;/)
  })
})
