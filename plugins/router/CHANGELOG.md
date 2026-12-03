# Router changelog

## Unreleased

## 0.1.0 (2026-12-03)

First release: suggests inspector, the factory, the pre-merge check or retro at the moment each fits, once per session.

- Added: the router mod. It suggests (never runs) `/inspector:inspect` when a prompt says something keeps breaking, `/factory` on a feature request, the pre-merge check after a pull request is opened, and `/retro:distill` after the fifth failed tool call. Each suggestion is context for the model, at most once per session.

