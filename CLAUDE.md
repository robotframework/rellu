## Agent skills

### Issue tracker

Issues live in GitHub Issues on robotframework/rellu (upstream, not the fork). See `docs/agents/issue-tracker.md`.

### Triage labels

Default triage labels, except `wontfix` maps to the existing `wont fix` label. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` at the root, ADRs in `docs/adr/`. See `docs/agents/domain.md`.

## Pointers

- Tests (cassettes, `invoke test --live`, the weekly live job) and the fork-based pull request flow: see CONTRIBUTING.md.
- `origin` is usually a fork. Branch from `upstream/main`, push to `origin`, and open pull requests against robotframework/rellu.
