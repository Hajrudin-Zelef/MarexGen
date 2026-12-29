// Pont vers les fichiers repris tels quels de MarexGen (win/), copiés
// byte pour byte dans src/repris/ en gardant la même arborescence que
// win/frontend/src/ : les imports internes de Robot.tsx
// (./panneaux/monpc-effets, ../phrases-robot, ../assets/robot-*.webp,
// ./robot.css) se résolvent donc sans toucher une ligne des copies.
// repris.test.ts compare chaque copie à son original de win/.
//
// Repris : monpc.css, monpc-effets.css, monpc-effets.ts (fond vivant,
// verre, cascade, lumière, onde, éclats, coupures), monpc-dessins.tsx
// (Fond, Ondes, icônes), Robot.tsx + robot.css + ses deux images,
// phrases-robot.ts (demandé par Robot.tsx).
// Non repris : MonPC.tsx (la page elle-même, propre à MarexGen).
export { default as Robot } from './repris/components/Robot'
export type { HumeurRobot } from './repris/components/Robot'
export { Fond, Icone, Ondes, RondEtat } from './repris/components/panneaux/monpc-dessins'
export {
  eclats,
  effetsCoupes,
  useCascade,
  useEffetsMonPC,
} from './repris/components/panneaux/monpc-effets'
