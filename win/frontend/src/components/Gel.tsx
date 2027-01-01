import { memo, type ReactNode } from 'react'

// Une page cachée garde son état mais n'est plus redessinée à chaque mot de
// SAM ni à chaque clic ailleurs : elle se met à jour en redevenant visible.
const Gel = memo(
  ({ children }: { visible: boolean; children: ReactNode }) => children,
  (avant, apres) => !avant.visible && !apres.visible,
)
export default Gel
