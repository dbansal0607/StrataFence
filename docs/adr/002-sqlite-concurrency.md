# ADR-002: SQLite WAL + Serialized `BEGIN IMMEDIATE` Evaluate-and-Commit

- **Status:** Accepted
- **Context:** Concurrent agents reading a shared compute budget or artifact approval state can suffer TOCTOU races if two proposals pass validation on the same stale snapshot.
- **Decision:** Use SQLite WAL mode with short `BEGIN IMMEDIATE` transactions wrapping only the authoritative reload -> counterfactual transition -> policy evaluation -> atomic state + hash-chained event commit. Never hold write transactions open across LLM inference or network I/O. Require `expected_state_version` and `(run_id, agent_id, idempotency_key, payload_hash)` binding.
- **Consequences:** Eliminates concurrent budget overruns and duplicate effects locally with zero external DB infrastructure; external non-transactional side effects in future production setups require outbox/reservation and Saga compensation patterns.
