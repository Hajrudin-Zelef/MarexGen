import { render, screen, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { app } from './wails'
import { LogoSite, useLogosSites } from './components/panneaux/LogoSite'

const IMAGE = 'data:image/png;base64,AAAA'

function Essai({ adresses }: { adresses: string[] }) {
  const logos = useLogosSites(adresses, true)
  return <>{adresses.map((a, i) => (
    <div key={a} data-testid={`s${i}`}><LogoSite nom={`Nom ${i}`} adresse={a} logos={logos} /></div>
  ))}</>
}

it('logos gardés d’abord, absents lus une fois par 8, initiale sinon', async () => {
  const adresses = Array.from({ length: 11 }, (_, i) => `https://www.s${i}.example`)
  const outil = vi.spyOn(app, 'PrixOutil').mockImplementation(async (_c, d: any) => d.lire
    ? { logos: Object.fromEntries(d.adresses.map((a: string) => [new URL(a).hostname.slice(4), IMAGE])), manquants: [] }
    : { logos: { 's0.example': IMAGE, 's1.example': '' }, manquants: d.adresses.slice(2) })
  const vue = render(<Essai adresses={adresses} />)
  expect(screen.getByTestId('s0').textContent).toBe('N')
  await waitFor(() => expect(screen.getByTestId('s10').querySelector('img')?.getAttribute('src')).toBe(IMAGE))
  expect(screen.getByTestId('s0').querySelector('img')).toBeTruthy()
  expect(screen.getByTestId('s1').textContent).toBe('N')
  expect(outil.mock.calls.map((c) => [(c[1] as any).adresses.length, (c[1] as any).lire])).toEqual(
    [[11, undefined], [8, true], [1, true]])
  vue.unmount()
  render(<Essai adresses={adresses} />)
  expect(screen.getByTestId('s10').querySelector('img')).toBeTruthy()
  expect(outil).toHaveBeenCalledTimes(3)
})
