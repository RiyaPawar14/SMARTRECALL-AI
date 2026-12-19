"""
Concept Dependency Engine using NetworkX directed graphs.
Analyzes prerequisite relationships for configurable engineering subjects (DBMS, Data Structures, AI)
and detects weak foundational concepts causing downstream struggle.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import networkx as nx
import plotly.graph_objects as go

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from database import db


class DependencyEngine:
    """Directed Acyclic Graph engine over configurable subject concepts."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path
        self.graph = nx.DiGraph()
        self.concepts_by_id: Dict[int, Dict[str, Any]] = {}
        self.reload()

    def reload(self) -> None:
        self.graph.clear()
        concepts = db.get_concepts(db_path=self.db_path)
        self.concepts_by_id = {c["concept_id"]: c for c in concepts}
        for c in concepts:
            self.graph.add_node(
                c["concept_id"],
                name=c["concept_name"],
                subject=c["subject_name"],
                subject_id=c["subject_id"],
                difficulty=c["difficulty_level"],
            )
        # Edge direction: prerequisite_concept_id -> concept_id (foundational -> advanced)
        for dep in db.get_dependencies(db_path=self.db_path):
            self.graph.add_edge(
                dep["prerequisite_concept_id"],
                dep["concept_id"],
                weight=dep["weight"],
            )

    def get_direct_prerequisites(self, concept_id: int) -> List[Dict[str, Any]]:
        if concept_id not in self.graph:
            return []
        preds = list(self.graph.predecessors(concept_id))
        return [self.concepts_by_id[p] for p in preds if p in self.concepts_by_id]

    def get_all_prerequisites_ordered(self, concept_id: int) -> List[Dict[str, Any]]:
        """Return all ancestor prerequisites ordered from most foundational to immediate."""
        if concept_id not in self.graph:
            return []
        ancestors = nx.ancestors(self.graph, concept_id)
        if not ancestors:
            return []
        sub = self.graph.subgraph(ancestors)
        try:
            ordered_ids = list(nx.topological_sort(sub))
        except nx.NetworkXUnfeasible:
            ordered_ids = list(ancestors)
        return [self.concepts_by_id[cid] for cid in ordered_ids if cid in self.concepts_by_id]

    def get_dependent_concepts(self, concept_id: int) -> List[Dict[str, Any]]:
        if concept_id not in self.graph:
            return []
        succs = list(self.graph.successors(concept_id))
        return [self.concepts_by_id[s] for s in succs if s in self.concepts_by_id]

    def get_all_descendants(self, concept_id: int) -> List[Dict[str, Any]]:
        if concept_id not in self.graph:
            return []
        desc = nx.descendants(self.graph, concept_id)
        return [self.concepts_by_id[d] for d in desc if d in self.concepts_by_id]

    def find_weak_prerequisites(
        self,
        concept_id: int,
        concept_performance: Dict[int, Dict[str, Any]],
        weak_prob_threshold: float = 0.65,
        weak_acc_threshold: float = 0.65,
    ) -> List[Dict[str, Any]]:
        """
        Inspect ancestor prerequisites of `concept_id` and return those that are
        weak (low accuracy or low predicted probability) or unattempted.
        """
        ordered_prereqs = self.get_all_prerequisites_ordered(concept_id)
        weak_list: List[Dict[str, Any]] = []
        for prereq in ordered_prereqs:
            pid = prereq["concept_id"]
            perf = concept_performance.get(pid, {})
            attempts = int(perf.get("attempts", 0))
            acc = perf.get("historical_accuracy")
            pred_prob = perf.get("predicted_probability", 0.65)

            is_weak = False
            reason = ""
            if attempts == 0:
                is_weak = True
                reason = "Prerequisite not yet practiced"
            elif (acc is not None and acc < weak_acc_threshold) or pred_prob < weak_prob_threshold:
                is_weak = True
                acc_str = f"{acc*100:.0f}%" if acc is not None else "N/A"
                reason = f"Weak prerequisite (accuracy {acc_str}, predicted {pred_prob*100:.0f}%)"

            if is_weak:
                weak_list.append({
                    **prereq,
                    "attempts": attempts,
                    "historical_accuracy": acc,
                    "predicted_probability": pred_prob,
                    "reason": reason,
                })
        weak_list.sort(key=lambda x: (0 if x["attempts"] > 0 else 1))
        return weak_list

    def _compute_layout(self, sub: nx.DiGraph, layout_mode: str = "Hierarchical DAG") -> Dict[int, tuple[float, float]]:
        if layout_mode == "Force-Directed":
            spring = nx.spring_layout(sub, k=1.8, iterations=60, seed=42)
            return {nid: (float(xy[0]) * 3.0, float(xy[1]) * 3.0) for nid, xy in spring.items()}

        layers: Dict[int, int] = {}
        try:
            for gen_idx, gen in enumerate(nx.topological_generations(sub)):
                for nid in sorted(gen):
                    layers[nid] = gen_idx
        except nx.NetworkXUnfeasible:
            for idx, nid in enumerate(sub.nodes):
                layers[nid] = idx

        by_layer: Dict[int, List[int]] = {}
        for nid, lyr in layers.items():
            by_layer.setdefault(lyr, []).append(nid)

        pos: Dict[int, tuple[float, float]] = {}
        for lyr, nids in by_layer.items():
            n_items = len(nids)
            for idx, nid in enumerate(nids):
                y = (idx - (n_items - 1) / 2.0) * 1.45
                pos[nid] = (float(lyr) * 2.4, y)
        return pos

    def build_subject_graph_figure(
        self,
        subject_name: str,
        concept_performance: Optional[Dict[int, Dict[str, Any]]] = None,
        selected_concept_id: Optional[int] = None,
        highlight_ids: Optional[Set[int]] = None,
        layout_mode: str = "Hierarchical DAG",
    ) -> go.Figure:
        """Create an interactive Plotly DAG visualization with directional edges and highlighting."""
        if subject_name == "All Subjects":
            sub_nodes = list(self.graph.nodes)
        else:
            sub_nodes = [
                nid for nid, data in self.graph.nodes(data=True)
                if data.get("subject") == subject_name
            ]
        sub = self.graph.subgraph(sub_nodes).copy()

        if len(sub.nodes) == 0:
            fig = go.Figure()
            fig.update_layout(title=f"No concepts found for {subject_name}")
            return fig

        pos = self._compute_layout(sub, layout_mode=layout_mode)

        weak_prereq_ids: Set[int] = set()
        dependent_ids: Set[int] = set()
        if selected_concept_id is not None and selected_concept_id in sub:
            if concept_performance is not None:
                weak_prereq_ids = {
                    w["concept_id"]
                    for w in self.find_weak_prerequisites(selected_concept_id, concept_performance)
                }
            else:
                weak_prereq_ids = set(nx.ancestors(sub, selected_concept_id))
            dependent_ids = set(nx.descendants(sub, selected_concept_id))

        # Split edges into normal vs highlighted path edges
        norm_ex, norm_ey = [], []
        hi_ex, hi_ey = [], []
        annotations = []

        for u, v in sub.edges():
            x0, y0 = pos[u]
            x1, y1 = pos[v]
            is_hi = (
                selected_concept_id is not None
                and (
                    (u in weak_prereq_ids and (v == selected_concept_id or v in weak_prereq_ids))
                    or (u == selected_concept_id and v in dependent_ids)
                )
            )
            if is_hi:
                hi_ex.extend([x0, x1, None])
                hi_ey.extend([y0, y1, None])
                arrow_color = "#DC2626" if u in weak_prereq_ids else "#8B5CF6"
            else:
                norm_ex.extend([x0, x1, None])
                norm_ey.extend([y0, y1, None])
                arrow_color = "#94A3B8"

            # Subtle directional arrow near target
            annotations.append(
                dict(
                    x=x0 + 0.82 * (x1 - x0),
                    y=y0 + 0.82 * (y1 - y0),
                    ax=x0 + 0.65 * (x1 - x0),
                    ay=y0 + 0.65 * (y1 - y0),
                    xref="x",
                    yref="y",
                    axref="x",
                    ayref="y",
                    showarrow=True,
                    arrowhead=2,
                    arrowsize=1.2,
                    arrowwidth=2 if is_hi else 1.3,
                    arrowcolor=arrow_color,
                )
            )

        traces = [
            go.Scatter(
                x=norm_ex,
                y=norm_ey,
                line=dict(width=1.8, color="#CBD5E1"),
                hoverinfo="none",
                mode="lines",
                name="Prerequisite Link",
            ),
            go.Scatter(
                x=hi_ex,
                y=hi_ey,
                line=dict(width=3.2, color="#8B5CF6"),
                hoverinfo="none",
                mode="lines",
                name="Active Dependency Path",
            ),
        ]

        node_x, node_y, node_text, node_color, node_sizes, line_colors, line_widths, hover_text = (
            [], [], [], [], [], [], [], []
        )
        for nid in sub.nodes():
            x, y = pos[nid]
            node_x.append(x)
            node_y.append(y)
            c_info = self.concepts_by_id[nid]
            name = c_info["concept_name"]
            node_text.append(name)

            perf = (concept_performance or {}).get(nid, {})
            attempts = int(perf.get("attempts", 0))
            prob = perf.get("predicted_probability")
            acc = perf.get("historical_accuracy")

            if attempts == 0 or prob is None:
                base_color = "#6366F1"
                status_line = "Not yet attempted"
            else:
                if prob < 0.55:
                    base_color = "#DC2626"
                elif prob < 0.75:
                    base_color = "#F59E0B"
                else:
                    base_color = "#16A34A"
                acc_s = f"{acc*100:.1f}%" if acc is not None else "N/A"
                status_line = f"Accuracy: {acc_s} ({attempts} attempts)<br>Predicted Prob: {prob*100:.1f}%"

            role_tag = ""
            if nid == selected_concept_id:
                line_colors.append("#172554")
                line_widths.append(4.5)
                node_sizes.append(34)
                role_tag = "<br><b>[SELECTED CONCEPT]</b>"
            elif nid in weak_prereq_ids:
                line_colors.append("#DC2626")
                line_widths.append(4.0)
                node_sizes.append(30)
                role_tag = "<br><b>[WEAK / UNPRACTICED PREREQUISITE]</b>"
            elif nid in dependent_ids:
                line_colors.append("#8B5CF6")
                line_widths.append(3.5)
                node_sizes.append(28)
                role_tag = "<br><b>[DEPENDENT CONCEPT]</b>"
            elif highlight_ids and nid in highlight_ids:
                line_colors.append("#2563EB")
                line_widths.append(3.5)
                node_sizes.append(30)
                role_tag = "<br><b>[SEARCH MATCH]</b>"
            else:
                line_colors.append("#FFFFFF")
                line_widths.append(2.0)
                node_sizes.append(24)

            node_color.append(base_color)
            hover_text.append(f"<b>{name}</b> ({c_info['subject_name']})<br>{status_line}{role_tag}")

        node_trace = go.Scatter(
            x=node_x,
            y=node_y,
            mode="markers+text",
            text=node_text,
            textposition="top center",
            textfont=dict(size=11, color="#172033"),
            hovertext=hover_text,
            hoverinfo="text",
            customdata=list(sub.nodes()),
            marker=dict(
                size=node_sizes,
                color=node_color,
                line=dict(width=line_widths, color=line_colors),
            ),
            name="Concepts",
        )
        traces.append(node_trace)

        fig = go.Figure(data=traces)
        title_txt = (
            "All Engineering Subjects — Concept Knowledge Dependency Graph"
            if subject_name == "All Subjects"
            else f"{subject_name} — Prerequisite Knowledge Graph"
        )
        fig.update_layout(
            title=title_txt,
            showlegend=False,
            hovermode="closest",
            dragmode="pan",
            annotations=annotations,
            margin=dict(b=20, l=20, r=20, t=52),
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            plot_bgcolor="#F5F7FC",
            paper_bgcolor="#FFFFFF",
            height=460 if subject_name == "All Subjects" else 400,
        )
        return fig
