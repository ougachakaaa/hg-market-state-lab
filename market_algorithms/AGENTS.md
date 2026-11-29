# Market Algorithms Agent Rules

Inherit the [repository Agent rules](../AGENTS.md). Start with the
[module authority](ARCHITECTURE.md), then read the contract for the affected algorithm.
Update the narrowest authority before changing financial semantics or the public API.

Keep computation pure and deterministic. Callers prepare inputs and establish completeness.
Use the repository-root Python environment and verify the affected algorithms and their
direct consumers under the root verification policy.
