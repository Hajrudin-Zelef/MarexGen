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
})
