# Futures Basis contract transitions

This [Futures Basis case](ARCHITECTURE.md) contract owns adjacent-session
transition detection. [Futures Slot Resolution](../../../../market_algorithms/futures/SLOT_RESOLUTION.md)
owns single-day mappings. [Inputs](INPUTS.md) supplies validated Calendar sessions
and final Futures Exports.

`detect_contract_transitions(product_code, candidate_sessions, resolutions)` returns
`TransitionResult` through `market_research.descriptive.cases.futures_basis`.
It revalidates every daily mapping against the public resolver before deriving
events. Quote availability does not affect transitions. [Observation](OBSERVATION.md)
owns series segments.

`CandidateSessions` carries the complete already-validated CFFEX `dates` tuple
and a nonempty `calendar_export_ref`. Transition detection requires strictly
increasing unique dates and exactly one valid daily result per candidate, for
one product. Missing, extra, unordered or mismatched results fail the whole call;
no transitions bridge an omitted candidate. It trusts the caller's validated
Calendar, never infers openings from weekdays or an exchange holiday formula.
An empty candidate sequence with no results is legal.

Real-to-real code changes produce `ContractTransition` with product, slot, both
dates/codes, metadata and evidence. Proven absent-to-present/present-to-absent
changes instead produce `AbsenceBoundary` with `appeared`/`disappeared` direction
and both Slot mappings. Both output tuples retain date then public Slot order.
Same-code and absent-to-absent pairs produce neither record. These records do not
define execution, returns or chart segments. Failures use the public `SlotResolutionError`. Invalid sequence inputs fail with
`invalid_resolution_sequence`, retaining the supplied results and candidate sessions.
Failures during single-day revalidation retain the resolver diagnostics.
