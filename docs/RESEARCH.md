# StrataFence — Technical Research & Literature Review

> **Tagline:** Intelligence can be distributed. Security cannot be fragmented.  
> **Research Phase Scope:** Primary literature, open-source agentic security toolkits, policy & telemetry standards, and foundational distributed systems / computer security theory.

---

## 1. Problem Definition & Evidence

Modern enterprise AI deployments are transitioning from isolated single-turn assistants to **multi-agent ecosystems** where specialized agents (researchers, summarizers, coders, reviewers, infrastructure allocators, publishers) exchange messages, derive artifacts, share resource pools, and invoke external tools concurrently.

Single-agent guardrails—such as system-prompt safety instructions, per-agent tool allowlists, and input/output content filters—fail when security depends on **collective, cross-agent, or stateful workflow invariants**. Specifically, three failure classes motivate StrataFence:

1. **Context-Fragmented Violations (CFVs):** Each individual agent operates within its local permissions and sees only a benign fragment of the workflow context, yet the composed sequence of actions violates an organizational policy (e.g., Agent A reads a restricted record -> Agent B summarizes it -> Agent C publishes the summary externally). Empirical evaluation in *Beyond Single-Agent Alignment* ([arXiv:2604.22879](https://arxiv.org/abs/2604.22879)) across frontier LLMs on the *PhantomEcosystem* benchmark found collective violation rates ranging from **14% to 98%** when models relied on self-alignment without external enforcement.
2. **Policy-Invisible Violations:** Individual tool calls appear syntactically valid, user-sanctioned, and semantically reasonable, yet violate policy because compliance depends on hidden entity attributes, cross-step state, or version/approval bindings omitted from the agent's prompt context. In *Policy-Invisible Violations in LLM-Based Agents* ([arXiv:2604.12177](https://arxiv.org/abs/2604.12177)), manual inspection of **600 execution traces** across five frontier models on the *PhantomPolicy* benchmark demonstrated persistent vulnerability when agents judge compliance solely from visible conversation context.
3. **Concurrent & Temporal State Races (TOCTOU):** Multiple autonomous agents concurrently reading shared state (e.g., a global compute budget or an artifact approval record) can each pass local checks against a stale snapshot while collectively exceeding global budgets or deploying unreviewed code artifacts.

---

## 2. Relevant Literature & Standards

| Reference | Core Contribution | Relevance to StrataFence |
| :--- | :--- | :--- |
| **Beyond Single-Agent Alignment: Preventing Context-Fragmented Violations in Multi-Agent Systems** ([arXiv:2604.22879](https://arxiv.org/abs/2604.22879)) | Formalizes Context-Fragmented Violations (CFVs) across "contextual islands"; proposes *Distributed Sentinel* with a Semantic Taint Token (STT) protocol and counterfactual graph simulation; introduces *PhantomEcosystem* (9 scenarios). | Directly informs StrataFence's cross-agent provenance taint tracking (`PUBLIC` -> `RESTRICTED`) and pre-execution counterfactual graph simulation. |
| **Policy-Invisible Violations in LLM-Based Agents** (Jie Wu & Ming Gong, [arXiv:2604.12177](https://arxiv.org/abs/2604.12177)) | Formalizes violations whose compliance facts are invisible at prompt time; introduces *PhantomPolicy* (8 categories) and *Sentinel* speculative knowledge-graph execution (*Allow / Block / Clarify*). | Validates treating agent tool calls as speculative mutations over a shared security-state graph before committing. |
| **OWASP GenAI Security Project — Top 10 for Agentic Applications (ASI01–ASI10)** ([genai.owasp.org](https://genai.owasp.org/)) | Taxonomy of agentic threats: Goal Hijack (ASI01), Tool Misuse (ASI02), Identity & Privilege Abuse (ASI03), Supply Chain (ASI04), RCE (ASI05), Memory Poisoning (ASI06), Insecure Inter-Agent Comm (ASI07), Cascading Failures (ASI08), Human-Agent Trust Exploitation (ASI09), Control Limits (ASI10). | Serves as the threat-modeling checklist for StrataFence's gateway, capability tokens, inter-agent provenance, and circuit breakers. |
| **AgentDojo** (ETH Zurich SpyLab & Invariant Labs, [github.com/ethz-spylab/agentdojo](https://github.com/ethz-spylab/agentdojo)) | Dynamic stateful benchmark measuring agent utility vs. indirect prompt injection across realistic tool suites (Workspace, Slack, Banking, Travel). | Informs our dual-metric benchmark design: measuring **both** breach prevention and safe task completion / false positives rather than blocking blindly. |
| **Reference Monitor & Complete Mediation** (Anderson, 1972; Saltzer & Schroeder, 1975) | Defines the Reference Validation Mechanism: tamperproof, always invoked (complete mediation), and small enough to verify. | Dictates keeping StrataFence's Trusted Computing Base (TCB) small and deterministic, completely separate from probabilistic LLM reasoning. |
| **Capability-Based Security & Confused Deputy** (Saltzer & Schroeder, 1975; Hardy, 1988) | Eliminates ambient authority by binding unforgeable, narrowly scoped capabilities to specific subjects and actions. | Drives StrataFence's runtime-assigned agent identities and capability checks inside the Pre-Execution Gateway. |
| **Information-Flow Control (IFC) & Taint Propagation** (Denning, 1976; Sabelfeld & Myers, 2003) | Lattice-based security labels with conservative propagation across derivations and explicit, authorized declassification. | Governs artifact classification inheritance (`max(input_labels)`) so summarization or paraphrasing cannot launder restricted data. |
| **Open Policy Agent (OPA)** ([openpolicyagent.org/docs/latest/](https://www.openpolicyagent.org/docs/latest/)) | Decouples Policy Enforcement Point (PEP) from declarative Policy Decision Point (PDP) with structured decision logs. | Inspires StrataFence's separation of the Gateway (PEP) from the typed Invariant Engine (PDP). |
| **OpenTelemetry GenAI Semantic Conventions** ([opentelemetry.io/docs/specs/semconv/](https://opentelemetry.io/docs/specs/semconv/)) | Standardized `gen_ai.*` span attributes for `create_agent`, `invoke_agent`, `execute_tool`, and privacy-safe content capture opt-in. | Shapes StrataFence's structured event schema and ensures sensitive raw payloads are omitted from telemetry. |

---

## 3. Existing Approaches & Competitor Comparison

| Capability | Prompt-Level Guardrails (e.g., system prompts, LLM-as-Judge) | Single-Agent Policy Wrappers (e.g., static tool ACLs) | Microsoft Agent Governance Toolkit ([GitHub](https://github.com/microsoft/agent-governance-toolkit)) | Research Prototypes (*Sentinel / Distributed Sentinel*) | **StrataFence (Our Implementation)** |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Deterministic Enforcement** | No (probabilistic, bypassable via injection) | Yes (per-tool) | Yes (YAML/Rego policy plane) | Yes (graph invariant verification) | **Yes** (typed Python predicate kernel, fail-closed) |
| **Cross-Agent Provenance & Taint** | No | No | Partial (telemetry/identity) | Yes (STT / knowledge graph) | **Yes** (NetworkX provenance DAG + lattice taint propagation) |
| **Concurrency & TOCTOU Protection** | No | Rarely | Partial | Limited focus | **Yes** (atomic state transactions, `expected_state_version`, idempotency keys) |
| **Counterfactual Pre-Execution Simulation** | No | No | No (evaluates immediate call) | Yes (speculative graph check) | **Yes** (pure `transition(state, action)` before commit) |
| **Minimum-Intervention Verified Recovery** | No (usually halts or retries blindly) | No (blanket deny) | Circuit breakers / halt | *Allow / Block / Clarify* | **Yes** (causal path extraction -> cost-ranked candidate plans -> simulated verification -> selective repair) |
| **Developer Integrability & Visual Workbench** | High (prompt only) | High | High (framework adapters) | Research scripts | **Yes** (FastAPI runtime + Python SDK + Pastel Bento Topology & Playground UI) |

*Note: Capabilities listed for Microsoft Agent Governance Toolkit and academic Sentinel systems reflect publicly documented architectures verified during research; no unverified performance claims are asserted.*

---

## 4. Research Gaps & Our Proposed Implementation

### Research Gaps Identified
1. **Blanket Blocking vs. Autonomy Preservation:** Existing policy engines typically either *Allow* or *Block* (occasionally *Clarify*), forcing entire multi-agent pipelines to fail when a single branch violates a collective invariant.
2. **Explainability of Collective Root Causes:** When a downstream agent (e.g., Publisher) is blocked because of an upstream agent's read (e.g., Researcher), naive gateways only report the terminal denial rather than the multi-hop causal chain.
3. **Concurrency Races in Shared Agent State:** Multi-agent benchmarks often execute sequentially, masking TOCTOU races where concurrent agents read the same budget or approval hash simultaneously.
4. **Advisory vs. Authoritative AI Boundary:** Many agentic guardrails blur the line between LLM reasoning and policy enforcement, allowing compromised or hallucinating guardian models to weaken hard invariants.

### What Is Inherited vs. Genuinely Differentiated
- **Inherited from Prior Research:**
  - Reference monitor & complete mediation architecture (Anderson 1972; Saltzer & Schroeder 1975).
  - PEP/PDP separation (OPA).
  - Context-fragmented & policy-invisible violation models, conservative taint propagation, and counterfactual graph simulation (*arXiv:2604.22879*, *arXiv:2604.12177*).
  - Dual utility-vs-security evaluation methodology (*AgentDojo*).
  - Hash-chained tamper-evident logging and Saga-style compensation concepts.
- **Genuinely Differentiated in StrataFence:**
  - **Minimum-Intervention Verified Recovery Loop:** When a collective violation is detected, StrataFence extracts the causal path from the NetworkX provenance graph, generates bounded candidate repairs (deterministic library + optional Gemini-assisted Recovery Guardian proposals), simulates every candidate through the counterfactual engine against mandatory invariants, ranks valid repairs by an explicit intervention cost function, and executes the minimal repair while allowing unaffected workflow branches to proceed.
  - **Transactionally Consistent Multi-Agent State:** Combines SQLite serialized/optimistic-versioned commits with `expected_state_version` and `idempotency_key` enforcement to prevent concurrent budget exhaustion and stale approval TOCTOU bugs.
  - **Developer-Integrable Runtime + Dual-Mode Observability:** Unifies a Python `StrataFenceGuard` SDK, FastAPI gateway, LangGraph orchestration, and a live SSE-backed React Flow causal topology & counterfactual diff UI that works identically in keyless **Offline Demo Mode** and **Live Gemini Mode**.

---

## 5. Key Technical Limitations (Honest Scope)

1. **Application-Layer Mediation Boundary:** Inside StrataFence's runtime and SDK, all synthetic/wrapped tools are completely mediated. Protecting arbitrary external agents that hold raw OS/network credentials outside the gateway requires OS/container/network sandboxing beyond an application runtime.
2. **Semantic Taint Granularity:** Conservative document-level lattice propagation (`max(inputs)`) prevents laundering via paraphrasing, but can introduce false positives if an agent extracts only genuinely public facts from a mixed document without an explicit declassification step.
3. **Bounded Counterfactual Lookahead:** Simulation models declared tool effects and known pending actions; it does not predict arbitrary unmodeled side effects of opaque external APIs or future unconstrained LLM prompts.
4. **Transactional Boundary for External Side Effects:** SQLite transactions guarantee atomicity for modeled internal state (resource pools, artifact classifications, approval hashes, audit ledger). External real-world side effects would require outbox patterns, durable reservations, and idempotent Saga compensators.
5. **Tamper-Evident, Not Tamper-Proof:** Application-level SHA-256 hash chaining detects post-hoc tampering of persisted SQLite event rows assuming the verifier holds an untampered checkpoint hash; a root-level attacker with write access to both the database and checkpoint store could rewrite the entire chain.

---

## 6. Verified References

1. **Beyond Single-Agent Alignment: Preventing Context-Fragmented Violations in Multi-Agent Systems** — [https://arxiv.org/abs/2604.22879](https://arxiv.org/abs/2604.22879)
2. **Policy-Invisible Violations in LLM-Based Agents** (Jie Wu, Ming Gong) — [https://arxiv.org/abs/2604.12177](https://arxiv.org/abs/2604.12177)
3. **Microsoft Agent Governance Toolkit** — [https://github.com/microsoft/agent-governance-toolkit](https://github.com/microsoft/agent-governance-toolkit)
4. **OWASP GenAI Security Project & Agentic AI Threats** — [https://genai.owasp.org/](https://genai.owasp.org/)
5. **AgentDojo (ETH Zurich SpyLab)** — [https://github.com/ethz-spylab/agentdojo](https://github.com/ethz-spylab/agentdojo)
6. **LangGraph (LangChain AI)** — [https://github.com/langchain-ai/langgraph](https://github.com/langchain-ai/langgraph)
7. **NetworkX Documentation** — [https://networkx.org/documentation/stable/](https://networkx.org/documentation/stable/)
8. **Open Policy Agent (OPA) Documentation** — [https://www.openpolicyagent.org/docs/latest/](https://www.openpolicyagent.org/docs/latest/)
9. **OpenTelemetry Semantic Conventions (GenAI)** — [https://opentelemetry.io/docs/specs/semconv/](https://opentelemetry.io/docs/specs/semconv/)
10. **Google Antigravity Documentation** — [https://antigravity.google/docs/](https://antigravity.google/docs/)
11. **Google GenAI Python SDK (`google-genai`)** — [https://ai.google.dev/](https://ai.google.dev/)
12. **Foundational Security Literature:**
    - Anderson, J. P. (1972). *Computer Security Technology Planning Study* (Reference Monitor).
    - Saltzer, J. H., & Schroeder, M. D. (1975). *The Protection of Information in Computer Systems* (Complete Mediation, Least Privilege, Capabilities).
    - Denning, D. E. (1976). *A Lattice Model of Secure Information Flow*.
    - Hardy, N. (1988). *The Confused Deputy: (or why capabilities might have been invented)*.
