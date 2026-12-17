- Fixed: at the round limit the approver runs with the last round's blocker and major findings still open, and its
  APPROVE over them was taken as it stood: the run went to ready, or straight to the PR with `autoPr` on. The factory
  now holds such an APPROVE for the person, with the count and the files (the findings' words stay in the run's
  record, `open-findings`, with the approver's own reason: the reason is posted on the run's issue).
  Approving it anyway is still the person's to do, and the PR says it was approved over findings the factory held.
- Fixed: the never-commit checks (a `.env`, a key outside the test folders, installed dependencies) looked at added
  files only. A change to such a file the base already tracks went into the factory's commit, and one the builder
  committed itself passed the branch-history scan. Both checks now take every change but a deletion: a staged change
  is left out of the commit and listed, a committed one stops the run. A staged-file scan git can't run now stops the
  run before the commit instead of reading as nothing staged. A repository that tracks a `.env` on purpose commits a
  change to it itself.
- Fixed: the sync with the latest base before the PR always fetched `origin`, so a run built on `upstream/<branch>` was
  merged with and checked on the fork's branch. It fetched with no check of the result, and a base it couldn't read
  read as synced. It now fetches the remote the run's base names, into that remote's tracking ref (branch names with
  slashes included); a remote that can't be reached, a fetch that fails, or a base git can't read after it stops the
  run for a Retry. A repository with no such remote, or a remote without the base branch (never pushed, or a commit
  named with `/factory base`), goes on, and the record says the branch wasn't synced.
- Fixed: a later section's finding at the same place and severity as an earlier one was dropped as its repeat, even
  when it made another claim. They still count as one finding, but the later claim's words stay on it ("Also listed
  at ... as: ..."), unless the earlier text already says them.
