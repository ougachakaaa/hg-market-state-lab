import type { GroupIdentity } from '../model/resultPresentation'

export function GroupLabel({ identity }: { identity: GroupIdentity | undefined }) {
  return <span><span aria-hidden="true" style={{ color: identity?.color }}>●</span> {identity?.label}</span>
}
