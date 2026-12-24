# Agent guidelines

## Commits

- Do not add a `Co-Authored-By: Claude …` trailer (or any AI co-author line) to commit messages or PR bodies. Commits are authored by the repo owner only.

## Agent skills

### Issue tracker

GitHub Issues on `ccomkhj/product-demo` via `gh`. See `docs/agents/issue-tracker.md` (kept on the maintainer's machine, not in git).

### Triage labels

Default five roles (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md` (also local).

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

## Engineering Principle

- DRY (Don't Repeat Yourself)
- KISS (Keep It Stupid and Simple)
- One line for docstring. Explain WHY the function is needed. Don't explain What it does. (You write the code which explains itself, consider readability.)