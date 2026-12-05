/**
 * Detailed metadata retrieval for a single installed skill.
 *
 * Reads frontmatter, checks the lock file, computes a live hash, audits
 * agent directories, and reports symlink status.  All operations are
 * fail-safe -- partial metadata is returned when individual sources are
 * unavailable.
 */

import { existsSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { hashDirectory } from '@agents/core/hash'
import { checkSymlink } from '@agents/core/symlink'
import { CliError, err, ok, type Result } from '@agents/core/types'
import {
  findLocalSkillDirectory,
  listLocalSkillDirectories,
} from '../../../context/skill/local-paths'
import type { AgentResolver } from '../../../context/agent/config'
import { readSkillFrontmatter } from '../../../context/manifest'
import type { SkillFrontmatter } from '../../../context/skill/schema'
// Importing lockfile registers the built-in 'skills' schema as a side effect.
import { readLockfile } from '../lockfile'
import type { LockfileV1 } from '../schemas'

// ---------------------------------------------------------------------------
// Error
// ---------------------------------------------------------------------------

export class InfoError extends CliError {}

// ---------------------------------------------------------------------------
// Options & output
// ---------------------------------------------------------------------------

export interface InfoOptions {
  json?: boolean
  quiet?: boolean
  global?: boolean
  cwd?: string
}

export interface SkillDetail {
  name: string
  path: string
  frontmatter: SkillFrontmatter | null
  source: string | null
  sourceType: string | null
  computedHash: string | null
  lockHash: string | null
  hashMatch: boolean
  installedAgents: string[]
  symlinkStatus: 'symlink' | 'copy' | 'missing'
  symlinkTarget: string | null
}

// ---------------------------------------------------------------------------
// Main function
// ---------------------------------------------------------------------------

/**
 * Get detailed metadata for a single installed skill.
 *
 * Reads frontmatter, checks lock file, computes hash, and audits agent dirs.
 * Returns Result to keep the never-throw pattern.
 *
 * @param resolver - Optional AgentResolver for detecting installed agents.
 * @param name - Skill name to look up.
 * @param opts - Info options.
 */
export async function skillInfo(
  resolver: AgentResolver | undefined,
  name: string,
  opts: InfoOptions = {}
): Promise<Result<SkillDetail>> {
  const cwd = opts.cwd ?? process.cwd()
  const skillsDir = join(cwd, 'content', 'skills')
  const resolved = findLocalSkillDirectory(skillsDir, name)
  const skillPath = resolved ?? join(skillsDir, name)

  // Keep partial metadata for an existing flat skill without a manifest.
  const incompleteFlatSkill =
    !resolved &&
    statSync(skillPath, { throwIfNoEntry: false })?.isDirectory() &&
    listLocalSkillDirectories(skillPath).length === 0
  if (!resolved && !incompleteFlatSkill) {
    return err(
      new InfoError(
        `Skill "${name}" not found on disk`,
        'E_SKILL_NOT_FOUND',
        `Check the skill name under ${skillsDir}`
      )
    )
  }

  // -- Frontmatter ----------------------------------------------------------
  const skillMdPath = join(skillPath, 'SKILL.md')
  const fmResult = await readSkillFrontmatter(skillMdPath)
  const frontmatter = fmResult.ok ? fmResult.value : null

  // -- Lock entry -----------------------------------------------------------
  const lockPath = join(cwd, 'skills-lock.json')
  const lockResult = await readLockfile<LockfileV1>('skills', lockPath)
  const lockData = lockResult.ok ? lockResult.value : null
  const lockEntry = lockData?.skills?.[name] ?? null

  // -- Live hash ------------------------------------------------------------
  let computedHash: string | null = null
  try {
    computedHash = await hashDirectory(skillPath)
  } catch {
    // hash unavailable -- leave null
  }

  // -- Installed agents -----------------------------------------------------
  const installed = resolver?.detectInstalled() ?? []
  const installedAgents: string[] = []
  for (const agent of installed) {
    const baseDir = resolver?.getBaseDir(agent.name, opts.global ?? false, cwd)
    if (!baseDir) continue
    const agentSkillPath = join(baseDir, name)
    if (existsSync(agentSkillPath)) {
      installedAgents.push(agent.name)
    }
  }

  // -- Symlink status -------------------------------------------------------
  let symlinkStatus: 'symlink' | 'copy' | 'missing' = 'missing'
  let symlinkTarget: string | null = null
  try {
    const status = await checkSymlink(skillPath)
    symlinkStatus = 'symlink'
    symlinkTarget = status.target
  } catch {
    // checkSymlink throws when the path is not a symlink (or does not exist).
    // If the path exists on disk it is a regular copy, otherwise missing.
    if (existsSync(skillPath)) {
      symlinkStatus = 'copy'
    }
  }

  return ok({
    name,
    path: skillPath,
    frontmatter,
    source: lockEntry?.source ?? null,
    sourceType: lockEntry?.sourceType ?? null,
    computedHash,
    lockHash: lockEntry?.computedHash ?? null,
    hashMatch:
      computedHash != null &&
      lockEntry?.computedHash != null &&
      computedHash === lockEntry.computedHash,
    installedAgents,
    symlinkStatus,
    symlinkTarget,
  })
}
