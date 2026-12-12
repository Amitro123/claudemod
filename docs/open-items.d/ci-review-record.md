## Planned, not built

| | `review_record` blocks a merge only once hygiene is a required status check; and a comment posted after the PR is ready doesn't rerun it (no `issue_comment` trigger: its run isn't attached to the PR's head) | Settings, Branches (the owner's); `.github/workflows/hygiene.yml` | Without the setting a red check shows and the merge still goes through. A record posted after marking ready leaves the check red until the next push or a re-run. | Make `session-links` and `review-record` required on `main`; review-pr keeps recording before it marks ready (step 7). |
