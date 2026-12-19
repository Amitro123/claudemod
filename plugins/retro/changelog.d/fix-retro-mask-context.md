- Fixed: `/retro:distill` and `/retro:trace` masked token shapes only. A credential written in context reached the
  digest: `DB_PASSWORD=x`, `postgres://user:pw@host`, `--password x`, `"api_key": "x"`, `?token=x`,
  `//registry/:_authToken=x`, `aws configure set aws_secret_access_key x` and an Azure `AccountKey=`. `mask()` now
  runs inspector's contextual rules, copied verbatim, and a test holds the copies equal.
- Fixed: the board refused `ghp_`, `glpat-` and the other token shapes, but not `npm_`, `AIza`, `sk_live_`/`rk_test_`
  or an `ASIA` key; those are refused now.
