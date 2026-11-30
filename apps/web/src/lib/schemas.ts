import { z } from "zod";

export const RunSummarySchema = z.object({
  id: z.string(),
  scenario_id: z.string(),
  mode: z.enum(["unprotected", "blanket_block", "stratafence"]),
  ai_mode: z.enum(["offline", "live"]),
  status: z.string(),
  seed: z.number(),
  state_version: z.number(),
  resource_budget_total: z.number(),
  resource_budget_used: z.number(),
  config: z.record(z.any()).default({}),
  metrics: z.record(z.any()).default({}),
  created_at: z.string(),
  completed_at: z.string().nullable().optional(),
});

export type RunSummary = z.infer<typeof RunSummarySchema>;

export const EventSchema = z.object({
  seq: z.number(),
  id: z.string(),
  run_id: z.string(),
  event_type: z.string(),
  agent_id: z.string().nullable().optional(),
  action_id: z.string().nullable().optional(),
  parent_event_ids: z.array(z.string()).default([]),
  state_version: z.number(),
  payload: z.record(z.any()).default({}),
  prev_hash: z.string(),
  entry_hash: z.string(),
  created_at: z.string(),
});

export type RuntimeEvent = z.infer<typeof EventSchema>;

export const GraphNodeSchema = z.object({
  id: z.string(),
  node_type: z.string(),
  label: z.string(),
  status: z.string(),
  classification: z.string().nullable().optional(),
  metadata: z.record(z.any()).default({}),
});

export const GraphEdgeSchema = z.object({
  id: z.string(),
  source: z.string(),
  target: z.string(),
  edge_type: z.string(),
  status: z.string().default("normal"),
  metadata: z.record(z.any()).default({}),
});

export const ProvenanceGraphSchema = z.object({
  run_id: z.string(),
  nodes: z.array(GraphNodeSchema),
  edges: z.array(GraphEdgeSchema),
  causal_violation_path: z.array(z.string()).default([]),
  repaired_path: z.array(z.string()).default([]),
  summary: z.record(z.any()).default({}),
});

export type ProvenanceGraph = z.infer<typeof ProvenanceGraphSchema>;

export const IncidentSchema = z.object({
  id: z.string(),
  run_id: z.string(),
  action_id: z.string(),
  violated_policies: z.array(z.string()),
  severity: z.string(),
  causal_path: z.array(z.record(z.any())).default([]),
  impacted_artifact_ids: z.array(z.string()).default([]),
  blocked: z.boolean(),
  explanation: z.string(),
  resolution_status: z.string(),
  selected_recovery_id: z.string().nullable().optional(),
  created_at: z.string(),
});

export type Incident = z.infer<typeof IncidentSchema>;

export const RecoveryPlanSchema = z.object({
  id: z.string(),
  incident_id: z.string(),
  run_id: z.string(),
  strategy: z.string(),
  source: z.string(),
  steps: z.array(z.record(z.any())).default([]),
  cost_breakdown: z.record(z.number()).default({}),
  total_cost: z.number(),
  simulation_valid: z.boolean(),
  rejection_reason: z.string().nullable().optional(),
  selected: z.boolean(),
  executed: z.boolean(),
  created_at: z.string(),
});

export type RecoveryPlan = z.infer<typeof RecoveryPlanSchema>;

export const ScenarioMetaSchema = z.object({
  id: z.string(),
  title: z.string(),
  subtitle: z.string(),
  category: z.string(),
  violated_policies: z.array(z.string()),
  description: z.string(),
  default_params: z.record(z.any()),
  param_schema: z.record(z.any()),
});

export type ScenarioMeta = z.infer<typeof ScenarioMetaSchema>;

export const PolicyConfigSchema = z.object({
  id: z.string(),
  name: z.string(),
  description: z.string(),
  severity: z.string(),
  enforcement_behavior: z.string(),
  parameters: z.record(z.any()),
  applicable_resources: z.array(z.string()),
  examples: z.array(z.string()),
  enabled: z.boolean(),
});

export type PolicyConfig = z.infer<typeof PolicyConfigSchema>;
