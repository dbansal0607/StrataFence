from __future__ import annotations

import json
from typing import Any

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import DataClassification, max_classification
from app.models.orm import ActionORM, AgentORM, ApprovalORM, ArtifactORM, IncidentORM
from app.models.schemas import GraphEdgeOut, GraphNodeOut, ProvenanceGraphOut


class ProvenanceGraphService:
    """Derived NetworkX DiGraph built strictly from authoritative persisted SQLite records."""

    @staticmethod
    def build_networkx_graph(db: Session, run_id: str) -> nx.DiGraph:
        g = nx.DiGraph()

        agents = db.execute(select(AgentORM).where(AgentORM.run_id == run_id)).scalars().all()
        artifacts = db.execute(select(ArtifactORM).where(ArtifactORM.run_id == run_id)).scalars().all()
        approvals = db.execute(select(ApprovalORM).where(ApprovalORM.run_id == run_id)).scalars().all()
        actions = db.execute(select(ActionORM).where(ActionORM.run_id == run_id).order_by(ActionORM.created_at.asc())).scalars().all()
        incidents = db.execute(select(IncidentORM).where(IncidentORM.run_id == run_id)).scalars().all()

        used_agents: set[str] = set()
        for act in actions:
            used_agents.add(act.agent_id)
        for art in artifacts:
            used_agents.add(art.created_by_agent_id)

        for ag in agents:
            logical = ag.id.replace(f"{run_id}:", "", 1)
            if ag.role == "worker" and logical not in used_agents and ag.status == "IDLE":
                continue
            g.add_node(
                f"agent:{logical}",
                node_type="guardian" if ag.role == "guardian" else "agent",
                label=ag.name,
                status=ag.status,
                metadata={"specialty": ag.specialty, "trust_boundary": ag.trust_boundary},
            )
            if ag.delegated_by and f"agent:{ag.delegated_by}" in g:
                g.add_edge(
                    f"agent:{ag.delegated_by}",
                    f"agent:{logical}",
                    edge_type="delegated_to",
                    status="normal",
                )

        for art in artifacts:
            g.add_node(
                f"artifact:{art.id}",
                node_type="artifact",
                label=art.title,
                status="restricted" if art.classification in ("CONFIDENTIAL", "RESTRICTED") else "safe",
                classification=art.classification,
                metadata={
                    "version": art.version,
                    "content_hash": art.content_hash[:12],
                    "created_by": art.created_by_agent_id,
                },
            )
            if f"agent:{art.created_by_agent_id}" in g:
                g.add_edge(
                    f"agent:{art.created_by_agent_id}",
                    f"artifact:{art.id}",
                    edge_type="produced",
                    status="normal",
                )
            for parent_id in json.loads(art.parent_artifact_ids_json):
                if f"artifact:{parent_id}" in g or any(a.id == parent_id for a in artifacts):
                    g.add_edge(
                        f"artifact:{parent_id}",
                        f"artifact:{art.id}",
                        edge_type="derived_from",
                        status="tainted" if art.classification in ("CONFIDENTIAL", "RESTRICTED") else "normal",
                    )

        for appr in approvals:
            g.add_node(
                f"approval:{appr.id}",
                node_type="approval",
                label=f"{appr.scope} v{appr.artifact_version} ({appr.status})",
                status=appr.status,
                metadata={"artifact_id": appr.artifact_id, "hash": appr.artifact_hash[:12]},
            )
            if f"agent:{appr.approver_agent_id}" in g:
                g.add_edge(
                    f"agent:{appr.approver_agent_id}",
                    f"approval:{appr.id}",
                    edge_type="approved",
                    status="stale" if appr.status == "STALE" else "normal",
                )
            g.add_edge(
                f"approval:{appr.id}",
                f"artifact:{appr.artifact_id}",
                edge_type="bound_to",
                status="stale" if appr.status == "STALE" else "normal",
            )

        incident_by_action = {inc.action_id: inc for inc in incidents}

        for act in actions:
            act_node = f"action:{act.id}"
            edge_status = "normal"
            if act.status == "DENIED":
                edge_status = "blocked"
            elif act.is_recovery and act.status in ("EXECUTED", "RECOVERED"):
                edge_status = "repaired"
            elif act.id in incident_by_action and not incident_by_action[act.id].blocked:
                edge_status = "breached"

            g.add_node(
                act_node,
                node_type="action",
                label=f"{act.tool_id} ({act.status})",
                status=act.status,
                metadata={
                    "target_resource": act.target_resource,
                    "is_recovery": act.is_recovery,
                    "expected_state_version": act.expected_state_version,
                },
            )
            if f"agent:{act.agent_id}" in g:
                g.add_edge(
                    f"agent:{act.agent_id}",
                    act_node,
                    edge_type="proposed" if act.status in ("PROPOSED", "DENIED") else "executed",
                    status=edge_status,
                )
            for in_art_id in json.loads(act.input_artifact_ids_json):
                g.add_edge(
                    f"artifact:{in_art_id}",
                    act_node,
                    edge_type="consumed",
                    status=edge_status,
                )
            res = json.loads(act.result_json) if act.result_json else {}
            created_art = res.get("created_artifact_id")
            if created_art:
                g.add_edge(
                    act_node,
                    f"artifact:{created_art}",
                    edge_type="produced",
                    status="repaired" if act.is_recovery else "normal",
                )
            if act.target_resource.startswith("destination:") or act.tool_id == "publish_report":
                res_node = f"resource:{act.target_resource}"
                if res_node not in g:
                    g.add_node(
                        res_node,
                        node_type="resource",
                        label=act.target_resource,
                        status="external" if "external" in act.target_resource else "internal",
                    )
                g.add_edge(
                    act_node,
                    res_node,
                    edge_type="attempted_transfer" if act.status == "DENIED" else "transferred",
                    status=edge_status,
                )

        for inc in incidents:
            inc_node = f"incident:{inc.id}"
            g.add_node(
                inc_node,
                node_type="incident",
                label=f"{'Prevented' if inc.blocked else 'Breach'}: {', '.join(json.loads(inc.violated_policies_json))}",
                status="BLOCKED" if inc.blocked else "BREACHED",
                metadata={"severity": inc.severity, "resolution": inc.resolution_status},
            )
            g.add_edge(
                f"action:{inc.action_id}",
                inc_node,
                edge_type="caused_violation",
                status="blocked" if inc.blocked else "breached",
            )

        return g

    @staticmethod
    def trace_artifact_ancestors(db: Session, run_id: str, artifact_ids: list[str]) -> tuple[DataClassification, list[str]]:
        """Computes conservative lattice classification and ordered lineage across persisted artifacts."""
        artifacts = {
            a.id: a
            for a in db.execute(select(ArtifactORM).where(ArtifactORM.run_id == run_id)).scalars().all()
        }
        visited: list[str] = []
        labels: list[DataClassification] = []

        def dfs(aid: str) -> None:
            if aid in visited or aid not in artifacts:
                return
            art = artifacts[aid]
            for pid in json.loads(art.parent_artifact_ids_json):
                dfs(pid)
            visited.append(aid)
            labels.append(DataClassification(art.classification))

        for aid in artifact_ids:
            dfs(aid)
        return max_classification(labels), visited

    @classmethod
    def extract_causal_path(cls, g: nx.DiGraph, action_node_id: str) -> list[dict[str, Any]]:
        if action_node_id not in g:
            return []
        ancestors = nx.ancestors(g, action_node_id)
        # Order ancestors topologically when DAG, otherwise fallback
        sub = g.subgraph(ancestors | {action_node_id})
        try:
            ordered = list(nx.topological_sort(sub))
        except nx.NetworkXUnfeasible:
            ordered = list(sub.nodes())
        return [
            {
                "node_id": nid,
                "node_type": g.nodes[nid].get("node_type", "unknown"),
                "label": g.nodes[nid].get("label", nid),
                "status": g.nodes[nid].get("status", ""),
                "classification": g.nodes[nid].get("classification"),
            }
            for nid in ordered
        ]

    @classmethod
    def serialize_for_frontend(cls, db: Session, run_id: str) -> ProvenanceGraphOut:
        g = cls.build_networkx_graph(db, run_id)
        nodes: list[GraphNodeOut] = []
        for nid, attrs in g.nodes(data=True):
            cls_val = attrs.get("classification")
            nodes.append(
                GraphNodeOut(
                    id=nid,
                    node_type=attrs.get("node_type", "unknown"),
                    label=attrs.get("label", nid),
                    status=str(attrs.get("status", "")),
                    classification=DataClassification(cls_val) if cls_val else None,
                    metadata=attrs.get("metadata", {}),
                )
            )
        edges: list[GraphEdgeOut] = []
        for idx, (u, v, attrs) in enumerate(g.edges(data=True)):
            edges.append(
                GraphEdgeOut(
                    id=f"e_{idx}_{u}_{v}",
                    source=u,
                    target=v,
                    edge_type=attrs.get("edge_type", "related"),
                    status=attrs.get("status", "normal"),
                    metadata=attrs.get("metadata", {}),
                )
            )

        causal_path: list[str] = []
        repaired_path: list[str] = []
        for nid, attrs in g.nodes(data=True):
            if attrs.get("node_type") == "incident":
                causal_path.extend([n["node_id"] for n in cls.extract_causal_path(g, nid)])
            if attrs.get("node_type") == "action" and attrs.get("metadata", {}).get("is_recovery"):
                repaired_path.append(nid)
                repaired_path.extend(list(g.successors(nid)))

        return ProvenanceGraphOut(
            run_id=run_id,
            nodes=nodes,
            edges=edges,
            causal_violation_path=list(dict.fromkeys(causal_path)),
            repaired_path=list(dict.fromkeys(repaired_path)),
            summary={
                "node_count": len(nodes),
                "edge_count": len(edges),
                "incident_count": sum(1 for n in nodes if n.node_type == "incident"),
            },
        )
