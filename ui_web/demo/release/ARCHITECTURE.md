# Release Requirements authority

Specializes [Demo](../ARCHITECTURE.md) and [deployment](../../deploy/ARCHITECTURE.md).
`requirements.json` declares required publication content, independently of Presets.
Its closed schema is `requirements.schema.json`. Registry and formal feature validators
remain the sole owners of Bundle membership and business DTO admission.

Each of the five registered [Bundles](../BUNDLES.md) has an exact request selection
and a content policy. Both Backtesting results must contain the same ordered sequence
of unique dates inside their request windows. Each result independently satisfies its
configured coverage endpoints and session count, formal window, and complete producer
coverage. Date-axis View points belong to that result's domain. At least one plotted
finite value is required. Formal DTO validation precedes these release checks. The
release check uses captured results, with no external calendar lookup or financial recomputation.
Chain and Premium require nonempty market results. Source disclosure stays truthful.
Local preflight validates existing payloads offline.

Requirements changes must be committed to main before publication. Their identity is
the SHA-256 of exact committed bytes, retained in the release gate evidence outside
the site with source SHA, Manifest identity and existing Artifact Receipt.

`npm run demo:release-check` validates requirements, admission and required content,
then public safety, the existing offline build and Receipt scan/verification. Any
failure returns nonzero and invalidates prior release evidence. The publisher runs it
in a clean checkout of the exact remote-main candidate; CI runs it independently.
Receipt source identity covers `ui_web/` and the canonical map and schema
referenced by the [Strategy Research Map contract](../../../docs/strategy-research/MAP_CONTRACT.md).

Agent intent, integration and recovery steps enter the [Release Runbook](RUNBOOK.md).

## Daily Calendar Spread predicates

Daily requires the exact preset date and product, an open session and six valid
market pair observations with actual contracts and metrics.
