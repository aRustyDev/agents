import { existsSync, readdirSync } from 'node:fs'
import { basename, join } from 'node:path'

/** Find skill bundles directly under the catalog or inside one category directory. */
export function listLocalSkillDirectories(root: string): string[] {
  const flat: string[] = []
  const grouped: string[] = []

  for (const entry of catalogEntries(root)) {
    const path = join(root, entry.name)
    if (existsSync(join(path, 'SKILL.md'))) {
      flat.push(path)
    } else if (entry.isDirectory()) {
      for (const skill of catalogEntries(path)) {
        const candidate = join(path, skill.name)
        if (existsSync(join(candidate, 'SKILL.md'))) grouped.push(candidate)
      }
    }
  }

  return [...flat, ...grouped]
}

/** Resolve a stable skill name, preferring an existing flat bundle. */
export function findLocalSkillDirectory(root: string, name: string): string | undefined {
  if (!existsSync(root)) return undefined
  const direct = join(root, name)
  return listLocalSkillDirectories(root).find((path) => basename(path) === name || path === direct)
}

function catalogEntries(path: string) {
  return readdirSync(path, { withFileTypes: true }).filter(
    (entry) =>
      !entry.name.startsWith('.') &&
      entry.name !== 'node_modules' &&
      (entry.isDirectory() || entry.isSymbolicLink())
  )
}
