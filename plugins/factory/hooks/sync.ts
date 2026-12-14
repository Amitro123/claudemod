// No imports, so the real-git tests (tests/sync.real-git.mjs) load it in plain Node.

// Where the run's base is synced from before the PR: the remote its baseRef names (`upstream/<b>` for a run built on
// a fork's upstream, the same remote prRepoOf opens the PR on), else origin, and the branch with any slashes in it.
// It was always origin before, so a run built on upstream/main was merged with, and checked on, the fork's main
// (review of 2026-12-15, F3). None when the run has no base branch.
export type SyncTarget = { remote: string; branch: string; ref: string }
export function syncTarget(baseRef: string | undefined): SyncTarget | null {
  const m = /^(origin|upstream)\/(.+)$/.exec(baseRef ?? '')
  const remote = m ? m[1]! : 'origin'
  const branch = m ? m[2]! : (baseRef ?? '')
  return branch ? { remote, branch, ref: `${remote}/${branch}` } : null
}

// The fetch names its destination, so the remote-tracking ref is the tip just fetched whatever the remote's
// configured refspec, and a branch the remote doesn't have fails the fetch instead of leaving an older ref to read.
export const fetchBaseArgs = (t: SyncTarget) => ['fetch', '--no-tags', t.remote, `+refs/heads/${t.branch}:refs/remotes/${t.ref}`]
