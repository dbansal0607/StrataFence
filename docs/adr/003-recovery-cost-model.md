# ADR-003: Counterfactual-Verified Minimum-Intervention Recovery

- **Status:** Accepted
- **Context:** Blanket halting blocks legitimate parallel work when one workflow branch violates a collective invariant.
- **Decision:** When `ActionGateway` denies an action in `stratafence` mode, `RecoveryEngine` generates bounded candidate repairs (deterministic + optional Gemini-assisted), simulates every step against mandatory policies, discards unsafe plans, ranks valid plans via a weighted intervention cost function, and executes the winning plan back through `ActionGateway`.
- **Consequences:** Preserves legitimate workflow objectives without ever weakening mandatory security policies, bounded by `STRATAFENCE_MAX_RECOVERY_ATTEMPTS`.
