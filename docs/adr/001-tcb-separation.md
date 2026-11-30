# ADR-001: Separation of Deterministic Enforcement Kernel from Agent Reasoning

- **Status:** Accepted
- **Context:** Multi-agent LLM workflows suffer from prompt injection, goal drift, context fragmentation, and model outages.
- **Decision:** Keep all hard security enforcement (`ActionGateway`, `PolicyEngine`, `CounterfactualSimulator`, `ProvenanceGraphService`) inside a deterministic Python TCB. Worker and Guardian LLMs produce typed Pydantic proposals/advisories only and can never override policy verdicts.
- **Consequences:** Enables 100% reproducible Offline Demo Mode without API keys, sub-millisecond policy evaluation (`p95 < 0.03 ms`), and immunity to guardian hallucination or API failures, at the cost of requiring explicit typed policy predicates rather than arbitrary natural-language rules.
