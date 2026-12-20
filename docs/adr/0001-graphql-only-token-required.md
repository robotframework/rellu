# 1. Use only GraphQL to talk to GitHub, and require a token

Date: 2026-12-20

## Status

Accepted. It ships in rellu 3.0. Work is tracked in #84, and the evidence is in #83.

## Context

rellu talked to GitHub through PyGithub over REST. Release notes for Robot Framework v3.2 took 116 requests and about 79 s in rellu 2.0.2. The REST improvements brought that down to 54 requests and about 32 s, which is still close to the anonymous limit of 60 requests an hour.

Anonymous runs were already incomplete: without a token, rellu cannot see the Priority field or release notes comments by private organization members. A GraphQL prototype fetched everything rellu needs in about 5 requests and 5.6 s, with byte-identical output.

## Decision

- Every GitHub call, for both release notes and label initialization, goes through the GraphQL API. PyGithub is dropped, with no REST fallback and no compatibility layer.
- A GitHub token is required. Without one, rellu stops before sending any request.
- All requests go through one request function, which uses `requests` with a 30 s timeout.
- Errors are strict. Any GraphQL error, a rejected token, a rate limit, a timeout, or a missing repository or milestone ends the run with a clear message. The one exception: a user lookup that finds no one leaves the mention as written. Partial release notes are never written.
- There is no pause and no retry. A run is a handful of requests, so the user reruns after a failure. This can be revisited if it causes problems.
- GraphQL responses are parsed once into typed Python objects. The rest of the code never sees GraphQL or REST data shapes.

## Options considered

- **GraphQL for comments and users, with REST for the issue list and as the fallback without a token.** This is the "gql-small" option from the prototype. It is not breaking, but it keeps two ways to talk to GitHub and two sets of cassettes.
- **GraphQL for release notes only, PyGithub kept for label initialization.** It keeps a whole dependency for one small task that already needs a token.

## Consequences

- This is a breaking change: anonymous use is gone.
- rellu's runtime dependencies are `invoke` and `requests`.
- Tests of the modules that read GitHub fake the request function. Release notes tests fake those modules and give typed objects. Recorded tests match on the request body, because every request goes to `/graphql`.
