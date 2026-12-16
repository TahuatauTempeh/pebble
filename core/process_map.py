# directly-follows graph (dfg) process map builder and polymorphic renderers
# computes frequency and performance overlays with activity and path sliders,
# and renders via graphviz 'dot' or a built-in layered matplotlib fallback

from abc import ABC, abstractmethod
from collections import defaultdict, deque
import math
import os
import shutil
import subprocess
import tempfile
import textwrap
from xml.sax.saxutils import escape as xml_escape

import matplotlib
matplotlib.use("Agg")
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
import matplotlib.patches as patches
import pandas as pd


class ProcessMapData:
    """encapsulates a filtered directly-follows process map and its summary statistics."""

    METRIC_LABELS = {
        "frequency_abs": "Absolute Frequency",
        "frequency_case": "Case Frequency",
        "perf_mean": "Mean Duration",
        "perf_median": "Median Duration",
        "perf_min": "Min Duration",
        "perf_max": "Max Duration",
        "perf_total": "Total Duration",
    }

    # constructor
    def __init__(
        self,
        activities,
        edges,
        start_activities,
        end_activities,
        metric_mode="frequency_abs",
        activity_pct=100,
        path_pct=35,
        hidden_case_count=0,
        total_cases=0,
        total_activities_in_log=0,
        total_edges_before_filter=0,
    ):
        # attributes
        self._activities = dict(activities)
        self._edges = dict(edges)
        self._start_activities = dict(start_activities)
        self._end_activities = dict(end_activities)
        self._metric_mode = metric_mode
        self._activity_pct = int(activity_pct)
        self._path_pct = int(path_pct)
        self._hidden_case_count = int(hidden_case_count)
        self._total_cases = int(total_cases)
        self._total_activities_in_log = int(total_activities_in_log)
        self._total_edges_before_filter = int(total_edges_before_filter)

    # getters
    def get_activities(self):
        return dict(self._activities)

    def get_edges(self):
        return dict(self._edges)

    def get_start_activities(self):
        return dict(self._start_activities)

    def get_end_activities(self):
        return dict(self._end_activities)

    def get_metric_mode(self):
        return self._metric_mode

    def get_metric_label(self):
        return self.METRIC_LABELS.get(self._metric_mode, self._metric_mode)

    def get_activity_pct(self):
        return self._activity_pct

    def get_path_pct(self):
        return self._path_pct

    def get_hidden_case_count(self):
        return self._hidden_case_count

    def get_total_cases(self):
        return self._total_cases

    def get_total_activities_in_log(self):
        return self._total_activities_in_log

    def get_total_edges_before_filter(self):
        return self._total_edges_before_filter

    # methods
    @staticmethod
    def format_duration(seconds):
        """format elapsed seconds cleanly for process map edge labels."""
        if seconds is None or (isinstance(seconds, float) and math.isnan(seconds)):
            return "0s"
        val = max(0.0, float(seconds))
        if val < 1.0:
            return f"{val * 1000:.0f}ms"
        if val < 60.0:
            return f"{val:.1f}s"
        if val < 3600.0:
            return f"{val / 60.0:.1f}m"
        if val < 86400.0:
            return f"{val / 3600.0:.1f}h"
        return f"{val / 86400.0:.1f}d"

    def format_edge_label(self, edge_stats):
        mode = self._metric_mode
        if mode == "frequency_abs":
            return f"{int(edge_stats['event_count']):,}"
        if mode == "frequency_case":
            return f"{int(edge_stats['case_count']):,} cases"
        metric_key_map = {
            "perf_mean": "mean_sec",
            "perf_median": "median_sec",
            "perf_min": "min_sec",
            "perf_max": "max_sec",
            "perf_total": "total_sec",
        }
        sec_key = metric_key_map.get(mode, "mean_sec")
        return self.format_duration(edge_stats.get(sec_key, 0.0))

    def get_edge_weight(self, edge_stats):
        mode = self._metric_mode
        if mode == "frequency_abs":
            return float(edge_stats.get("event_count", 0))
        if mode == "frequency_case":
            return float(edge_stats.get("case_count", 0))
        metric_key_map = {
            "perf_mean": "mean_sec",
            "perf_median": "median_sec",
            "perf_min": "min_sec",
            "perf_max": "max_sec",
            "perf_total": "total_sec",
        }
        sec_key = metric_key_map.get(mode, "mean_sec")
        return float(edge_stats.get(sec_key, 0.0) or 0.0)

    def build_summary_text(self):
        return (
            f"Showing {len(self._activities):,}/{self._total_activities_in_log:,} activities "
            f"({self._activity_pct}%)  ·  "
            f"{len(self._edges):,}/{self._total_edges_before_filter:,} paths ({self._path_pct}%)  ·  "
            f"Metric: {self.get_metric_label()}  ·  "
            f"Cases hidden by activity slider: {self._hidden_case_count:,}/{self._total_cases:,}"
        )


class ProcessMapBuilder:
    """computes Disco-style DFG ProcessMapData cleanly from any EventLogData."""

    # constructor
    def __init__(self):
        # attributes
        self._projection_cache = {}

    # methods
    def build_map(
        self,
        event_log,
        metric_mode="frequency_abs",
        activity_pct=100,
        path_pct=35,
    ):
        if event_log is None or event_log.get_total_events() == 0:
            raise ValueError("Loaded event log is empty; cannot compute process map.")

        if metric_mode not in ProcessMapData.METRIC_LABELS:
            raise ValueError(f"Unsupported process map metric: {metric_mode}")

        clamped_act_pct = max(1, min(100, int(round(float(activity_pct)))))
        clamped_path_pct = max(1, min(100, int(round(float(path_pct)))))

        cache_key = (id(event_log), event_log.get_total_events(), clamped_act_pct)
        cached_proj = self._projection_cache.get(cache_key)

        if cached_proj is None:
            cached_proj = self._compute_projection(event_log, clamped_act_pct)
            self._projection_cache[cache_key] = cached_proj
            while len(self._projection_cache) > 10:
                oldest_key = next(iter(self._projection_cache))
                self._projection_cache.pop(oldest_key, None)

        kept_activities = cached_proj["kept_activities"]
        start_activities = cached_proj["start_activities"]
        end_activities = cached_proj["end_activities"]
        all_edges = cached_proj["all_edges"]
        hidden_case_count = cached_proj["hidden_case_count"]
        total_cases = cached_proj["total_cases"]
        total_activities_in_log = cached_proj["total_activities_in_log"]

        filtered_edges = self._filter_edges_by_path_pct(
            all_edges=all_edges,
            kept_activities=set(kept_activities.keys()),
            path_pct=clamped_path_pct,
        )

        return ProcessMapData(
            activities=kept_activities,
            edges=filtered_edges,
            start_activities=start_activities,
            end_activities=end_activities,
            metric_mode=metric_mode,
            activity_pct=clamped_act_pct,
            path_pct=clamped_path_pct,
            hidden_case_count=hidden_case_count,
            total_cases=total_cases,
            total_activities_in_log=total_activities_in_log,
            total_edges_before_filter=len(all_edges),
        )

    def _compute_projection(self, event_log, clamped_act_pct):
        dataframe = event_log.get_dataframe()
        case_col = event_log.get_case_column()
        act_col = event_log.get_activity_column()
        ts_col = event_log.get_timestamp_column()
        total_cases = event_log.get_total_cases()

        # compute activity frequencies in original active log
        act_counts = (
            dataframe.groupby(act_col, sort=False)
            .agg(
                event_count=(act_col, "size"),
                case_count=(case_col, "nunique"),
            )
            .reset_index()
            .sort_values(by=["event_count", act_col], ascending=[False, True])
            .reset_index(drop=True)
        )
        total_activities_in_log = int(len(act_counts))
        keep_count = max(
            1,
            min(
                total_activities_in_log,
                int(math.ceil(total_activities_in_log * (clamped_act_pct / 100.0))),
            ),
        )

        kept_df = act_counts.iloc[:keep_count]
        kept_activities = {
            str(row[act_col]): {
                "event_count": int(row["event_count"]),
                "case_count": int(row["case_count"]),
            }
            for _idx, row in kept_df.iterrows()
        }
        kept_set = set(kept_activities.keys())

        # project dataframe onto kept activities so paths across hidden steps merge
        proj_df = dataframe.loc[
            dataframe[act_col].isin(kept_set),
            [case_col, act_col, ts_col],
        ].copy()
        proj_df[act_col] = proj_df[act_col].astype(str)

        visible_cases = int(proj_df[case_col].nunique()) if not proj_df.empty else 0
        hidden_case_count = max(0, total_cases - visible_cases)

        start_activities = {}
        end_activities = {}
        all_edges = {}

        if not proj_df.empty:
            first_acts = proj_df.groupby(case_col, sort=False)[act_col].first()
            start_activities = {
                str(act): int(cnt) for act, cnt in first_acts.value_counts().items()
            }
            last_acts = proj_df.groupby(case_col, sort=False)[act_col].last()
            end_activities = {
                str(act): int(cnt) for act, cnt in last_acts.value_counts().items()
            }

            same_case = proj_df[case_col].shift(-1) == proj_df[case_col]
            if same_case.any():
                delta_seconds = (
                    proj_df[ts_col].shift(-1) - proj_df[ts_col]
                ).dt.total_seconds().clip(lower=0.0)
                transitions_df = pd.DataFrame({
                    "src": proj_df[act_col].loc[same_case].to_numpy(),
                    "dst": proj_df[act_col].shift(-1).loc[same_case].to_numpy(),
                    "case_id": proj_df[case_col].loc[same_case].to_numpy(),
                    "delta_sec": delta_seconds.loc[same_case].to_numpy(),
                })
                grouped_edges = (
                    transitions_df.groupby(["src", "dst"], sort=False)
                    .agg(
                        event_count=("case_id", "size"),
                        case_count=("case_id", "nunique"),
                        mean_sec=("delta_sec", "mean"),
                        median_sec=("delta_sec", "median"),
                        min_sec=("delta_sec", "min"),
                        max_sec=("delta_sec", "max"),
                        total_sec=("delta_sec", "sum"),
                    )
                    .reset_index()
                )
                for _idx, row in grouped_edges.iterrows():
                    all_edges[(str(row["src"]), str(row["dst"]))] = {
                        "event_count": int(row["event_count"]),
                        "case_count": int(row["case_count"]),
                        "mean_sec": float(row["mean_sec"]),
                        "median_sec": float(row["median_sec"]),
                        "min_sec": float(row["min_sec"]),
                        "max_sec": float(row["max_sec"]),
                        "total_sec": float(row["total_sec"]),
                    }

        return {
            "kept_activities": kept_activities,
            "start_activities": start_activities,
            "end_activities": end_activities,
            "all_edges": all_edges,
            "hidden_case_count": hidden_case_count,
            "total_cases": total_cases,
            "total_activities_in_log": total_activities_in_log,
        }

    @staticmethod
    def _filter_edges_by_path_pct(all_edges, kept_activities, path_pct):
        """retain top paths by frequency while keeping connected activities linked."""
        if not all_edges or path_pct >= 100:
            return dict(all_edges)

        sorted_items = sorted(
            all_edges.items(),
            key=lambda item: (-item[1]["event_count"], -item[1]["case_count"], item[0]),
        )
        target_count = max(1, int(math.ceil(len(sorted_items) * (path_pct / 100.0))))
        selected = dict(sorted_items[:target_count])

        # ensure any kept activity that participates in edges has at least its strongest edge
        connected = set()
        for src, dst in selected:
            connected.add(src)
            connected.add(dst)

        for act in sorted(kept_activities):
            if act in connected:
                continue
            for edge_key, stats in sorted_items:
                if edge_key[0] == act or edge_key[1] == act:
                    selected[edge_key] = stats
                    connected.add(edge_key[0])
                    connected.add(edge_key[1])
                    break

        return selected


class BaseProcessMapRenderer(ABC):
    """abstract base class for rendering a ProcessMapData diagram to png or svg."""

    # constructor
    def __init__(self, rankdir="LR"):
        normalized_dir = str(rankdir).strip().upper()
        self._rankdir = normalized_dir if normalized_dir in ("LR", "TB") else "LR"

    # getters
    def get_rankdir(self):
        return self._rankdir

    @abstractmethod
    def get_renderer_name(self):
        """return a readable renderer label."""

    @abstractmethod
    def is_available(self):
        """return True when backend dependencies exist."""

    # methods
    @abstractmethod
    def render_to_file(self, map_data, output_path, dpi=150):
        """render map_data into output_path (.png or .svg) and return output_path."""

    @staticmethod
    def _ensure_parent_dir(output_path):
        parent_dir = os.path.dirname(os.path.abspath(output_path))
        if parent_dir and not os.path.exists(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)


class GraphvizProcessMapRenderer(BaseProcessMapRenderer):
    """renders ProcessMapData via Graphviz 'dot' with Disco-style rounded cards."""

    # getters
    def get_renderer_name(self):
        return f"Graphviz Process Map ({self._rankdir})"

    def is_available(self):
        return shutil.which("dot") is not None

    # methods
    def render_to_file(self, map_data, output_path, dpi=150):
        if not self.is_available():
            raise RuntimeError("Graphviz 'dot' executable is not installed on PATH.")

        self._ensure_parent_dir(output_path)
        ext = os.path.splitext(output_path)[1].lstrip(".").lower() or "png"
        if ext not in ("png", "svg"):
            ext = "png"

        dot_source = self._build_dot_source(map_data)
        fd, dot_path = tempfile.mkstemp(suffix=".dot")
        os.close(fd)
        try:
            with open(dot_path, "w", encoding="utf-8") as handle:
                handle.write(dot_source)

            cmd = ["dot", f"-T{ext}"]
            if ext == "png":
                cmd.append(f"-Gdpi={int(dpi or 150)}")
            cmd.extend([dot_path, "-o", output_path])
            completed = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if completed.returncode != 0:
                raise RuntimeError(
                    f"Graphviz failed to render Process Map: {completed.stderr.strip()}"
                )
        finally:
            if os.path.exists(dot_path):
                os.remove(dot_path)

        return output_path

    def _build_dot_source(self, map_data):
        activities = map_data.get_activities()
        edges = map_data.get_edges()
        starts = map_data.get_start_activities()
        ends = map_data.get_end_activities()
        metric_mode = map_data.get_metric_mode()

        node_ids = {act: f"n{idx}" for idx, act in enumerate(sorted(activities.keys()))}
        max_weight = max(
            [map_data.get_edge_weight(stats) for stats in edges.values()] + [1.0]
        )

        lines = [
            "digraph ProcessMap {",
            f'  rankdir="{self._rankdir}";',
            '  bgcolor="white";',
            '  graph [splines="polyline", nodesep="0.55", ranksep="0.75", pad="0.35"];',
            '  node [fontname="Helvetica", fontsize="10"];',
            '  edge [fontname="Helvetica", fontsize="9", color="#475569"];',
            '  __start__ [shape=circle, style=filled, fillcolor="#16a34a", color="#15803d", fontcolor="white", width="0.55", fixedsize=true, label="Start"];',
            '  __end__ [shape=doublecircle, style=filled, fillcolor="#dc2626", color="#991b1b", fontcolor="white", width="0.52", fixedsize=true, label="End"];',
        ]

        max_act_count = max([info["event_count"] for info in activities.values()] + [1])
        for act, node_id in node_ids.items():
            info = activities[act]
            ratio = info["event_count"] / max_act_count
            fill_hex = "#dbeafe" if ratio >= 0.55 else ("#eff6ff" if ratio >= 0.2 else "#f8fafc")
            count_text = (
                f"{info['case_count']:,} cases"
                if metric_mode == "frequency_case"
                else f"{info['event_count']:,}"
            )
            wrapped_name = "\\n".join(textwrap.wrap(act, width=22)) or act
            safe_label = self._escape_dot(f"{wrapped_name}\\n({count_text})")
            lines.append(
                f'  {node_id} [shape=box, style="rounded,filled", fillcolor="{fill_hex}", '
                f'color="#2563eb", penwidth="1.4", fontcolor="#0f172a", label="{safe_label}"];'
            )

        for act, count in sorted(starts.items()):
            if act in node_ids:
                lines.append(
                    f'  __start__ -> {node_ids[act]} [style="dashed", color="#16a34a", '
                    f'penwidth="1.3", label=" {count:,}"];'
                )

        for (src, dst), stats in edges.items():
            if src not in node_ids or dst not in node_ids:
                continue
            weight = map_data.get_edge_weight(stats)
            penwidth = 1.0 + (3.2 * (weight / max_weight if max_weight > 0 else 0.0))
            label = self._escape_dot(map_data.format_edge_label(stats))
            lines.append(
                f'  {node_ids[src]} -> {node_ids[dst]} [penwidth="{penwidth:.2f}", '
                f'color="#334155", label=" {label} "];'
            )

        for act, count in sorted(ends.items()):
            if act in node_ids:
                lines.append(
                    f'  {node_ids[act]} -> __end__ [style="dashed", color="#dc2626", '
                    f'penwidth="1.3", label=" {count:,}"];'
                )

        lines.append("}")
        return "\n".join(lines)

    @staticmethod
    def _escape_dot(text):
        return (
            str(text)
            .replace('"', '\\"')
            .replace("\n", "\\n")
        )


class MatplotlibProcessMapRenderer(BaseProcessMapRenderer):
    """built-in layered Sugiyama-style fallback renderer for ProcessMapData."""

    # getters
    def get_renderer_name(self):
        return f"Built-in Layered Process Map ({self._rankdir})"

    def is_available(self):
        return True

    # methods
    def render_to_svg_string(self, map_data):
        """generate a lightweight native SVG string in milliseconds without Matplotlib overhead."""
        activities = map_data.get_activities()
        edges = map_data.get_edges()
        starts = map_data.get_start_activities()
        ends = map_data.get_end_activities()
        metric_mode = map_data.get_metric_mode()

        node_specs = self._compute_node_specs(activities, metric_mode)
        layers = self._assign_layers(activities, edges, starts)
        positions = self._compute_positions(layers, activities)

        placed_boxes = [
            (
                positions[act][0],
                positions[act][1],
                node_specs[act]["w"] * 0.52,
                node_specs[act]["h"] * 0.55,
            )
            for act in activities
            if act in positions
        ]
        placed_labels = []
        extra_bounds_x = []
        extra_bounds_y = []

        max_weight = max(
            [map_data.get_edge_weight(stats) for stats in edges.values()] + [1.0]
        )

        edge_paths = []
        edge_labels = []

        # endpoint dashed connectors (top 6 when crowded)
        for anchor_key, counts, is_start in (
            ("__START__", starts, True),
            ("__END__", ends, False),
        ):
            if anchor_key not in positions or not counts:
                continue
            ax_x, ax_y = positions[anchor_key]
            items = [
                (act, cnt)
                for act, cnt in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
                if act in positions
            ]
            if len(items) > 10:
                items = items[:6]
            color = "#16a34a" if is_start else "#dc2626"
            marker_id = "arrow-green" if is_start else "arrow-red"
            badge_r = 0.34
            for idx, (act, _cnt) in enumerate(items):
                nx, ny = positions[act]
                nw, nh = node_specs[act]["w"], node_specs[act]["h"]
                if self._rankdir == "LR":
                    pt_badge = (ax_x + (badge_r if is_start else -badge_r), ax_y)
                    pt_node = (nx - nw * 0.5 if is_start else nx + nw * 0.5, ny)
                else:
                    pt_badge = (ax_x, ax_y + (-badge_r if is_start else badge_r))
                    pt_node = (nx, ny + nh * 0.5 if is_start else ny - nh * 0.5)
                s_pt, e_pt = (pt_badge, pt_node) if is_start else (pt_node, pt_badge)
                rad = 0.12 if idx % 2 == 0 else -0.12
                ctrl = self._arc_ctrl_point(s_pt, e_pt, rad)
                edge_paths.append((s_pt, ctrl, e_pt, color, 1.4, 0.45, True, marker_id))

        sorted_edges = sorted(
            edges.items(),
            key=lambda item: map_data.get_edge_weight(item[1]),
        )
        for (src, dst), stats in sorted_edges:
            if src not in positions or dst not in positions:
                continue
            sx, sy = positions[src]
            dx, dy = positions[dst]
            sw, sh = node_specs[src]["w"], node_specs[src]["h"]
            dw, dh = node_specs[dst]["w"], node_specs[dst]["h"]
            weight = map_data.get_edge_weight(stats)
            stroke_w = 1.3 + 3.4 * (weight / max_weight if max_weight > 0 else 0.0)
            label = map_data.format_edge_label(stats)

            if src == dst:
                loop_top = sy + sh * 0.5 + 0.95
                s_pt = (sx - sw * 0.18, sy + sh * 0.5)
                e_pt = (sx + sw * 0.18, sy + sh * 0.5)
                ctrl = (sx, loop_top + 0.25)
                edge_paths.append((s_pt, ctrl, e_pt, "#475569", stroke_w, 0.85, False, "arrow-dark"))
                lx, ly = self._nudge_label_position(sx, loop_top, placed_labels, placed_boxes)
                placed_labels.append((lx, ly))
                extra_bounds_y.append(ly + 0.45)
                edge_labels.append((lx, ly, label, "#f8fafc"))
                continue

            has_reverse = (dst, src) in edges and src != dst
            if self._rankdir == "LR":
                is_backward = dx < sx - 0.1
                is_same_layer = abs(dx - sx) <= 0.1
            else:
                is_backward = dy > sy + 0.1
                is_same_layer = abs(dy - sy) <= 0.1

            s_pt, e_pt, rad = self._compute_edge_ports(
                sx, sy, sw, sh, dx, dy, dw, dh, is_backward, is_same_layer, has_reverse
            )
            ctrl = self._arc_ctrl_point(s_pt, e_pt, rad)
            edge_paths.append(
                (s_pt, ctrl, e_pt, "#334155", stroke_w, 0.78 if is_backward else 0.88, False, "arrow-dark")
            )

            t_param = 0.5 if not has_reverse else (0.38 if src < dst else 0.62)
            px, py = self._point_on_arc(s_pt, e_pt, rad, t_param=t_param)
            if is_backward:
                extra_bounds_x.append(px)
                extra_bounds_y.append(py + (0.45 if rad > 0 else -0.45))
            lx, ly = self._nudge_label_position(px, py, placed_labels, placed_boxes)
            placed_labels.append((lx, ly))
            edge_labels.append((lx, ly, label, "#ffffff"))

        all_xs = [pos[0] for pos in positions.values()] + extra_bounds_x
        all_ys = [pos[1] for pos in positions.values()] + extra_bounds_y
        max_w = max([s["w"] for s in node_specs.values()] + [1.8])
        max_h = max([s["h"] for s in node_specs.values()] + [0.9])
        min_x = min(all_xs) - max_w * 0.75
        max_x = max(all_xs) + max_w * 0.75
        min_y = min(all_ys) - max_h * 0.95
        max_y = max(all_ys) + max_h * 0.95

        px_unit = 72.0
        width_px = max(320.0, (max_x - min_x) * px_unit)
        height_px = max(220.0, (max_y - min_y) * px_unit)

        def to_px(pt):
            return ((pt[0] - min_x) * px_unit, (max_y - pt[1]) * px_unit)

        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width_px:.1f} {height_px:.1f}" '
            f'width="{width_px:.1f}" height="{height_px:.1f}" style="font-family:-apple-system,Helvetica,Arial,sans-serif">',
            '<rect width="100%" height="100%" fill="#ffffff"/>',
            "<defs>"
            '<marker id="arrow-dark" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#334155"/></marker>'
            '<marker id="arrow-green" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#16a34a"/></marker>'
            '<marker id="arrow-red" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#dc2626"/></marker>'
            "</defs>",
        ]

        for s_pt, ctrl, e_pt, color, sw_px, alpha, dashed, marker_id in edge_paths:
            x1, y1 = to_px(s_pt)
            cx, cy = to_px(ctrl)
            x2, y2 = to_px(e_pt)
            dash_attr = ' stroke-dasharray="5,4"' if dashed else ""
            parts.append(
                f'<path d="M {x1:.1f} {y1:.1f} Q {cx:.1f} {cy:.1f} {x2:.1f} {y2:.1f}" '
                f'fill="none" stroke="{color}" stroke-width="{sw_px:.2f}" stroke-opacity="{alpha:.2f}"'
                f'{dash_attr} marker-end="url(#{marker_id})"/>'
            )

        max_act_count = max([info["event_count"] for info in activities.values()] + [1])
        for act, info in activities.items():
            nx, ny = to_px(positions[act])
            spec = node_specs[act]
            bw = spec["w"] * px_unit
            bh = spec["h"] * px_unit
            ratio = info["event_count"] / max_act_count
            fill_hex = "#dbeafe" if ratio >= 0.55 else ("#eff6ff" if ratio >= 0.2 else "#f8fafc")
            parts.append(
                f'<rect x="{nx - bw / 2.0:.1f}" y="{ny - bh / 2.0:.1f}" width="{bw:.1f}" height="{bh:.1f}" '
                f'rx="10" ry="10" fill="{fill_hex}" stroke="#2563eb" stroke-width="1.6"/>'
            )
            lines = spec["label"].split("\n")
            line_h = 13.5
            start_y = ny - ((len(lines) - 1) * line_h) / 2.0
            for i, line in enumerate(lines):
                parts.append(
                    f'<text x="{nx:.1f}" y="{start_y + i * line_h:.1f}" text-anchor="middle" '
                    f'dominant-baseline="central" font-size="11" font-weight="700" fill="#0f172a">'
                    f"{xml_escape(line)}</text>"
                )

        if "__START__" in positions:
            sx, sy = to_px(positions["__START__"])
            r_px = 0.32 * px_unit
            parts.append(
                f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{r_px:.1f}" fill="#16a34a" stroke="#15803d" stroke-width="1.8"/>'
                f'<text x="{sx:.1f}" y="{sy:.1f}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="11" font-weight="700" fill="#ffffff">Start</text>'
            )

        if "__END__" in positions:
            ex, ey = to_px(positions["__END__"])
            r_px = 0.32 * px_unit
            parts.append(
                f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="{r_px:.1f}" fill="#dc2626" stroke="#991b1b" stroke-width="1.8"/>'
                f'<text x="{ex:.1f}" y="{ey:.1f}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="11" font-weight="700" fill="#ffffff">End</text>'
            )

        for lx, ly, label, bg_hex in edge_labels:
            px_x, px_y = to_px((lx, ly))
            pill_w = max(32.0, len(label) * 6.5 + 10.0)
            pill_h = 17.0
            parts.append(
                f'<rect x="{px_x - pill_w / 2.0:.1f}" y="{px_y - pill_h / 2.0:.1f}" width="{pill_w:.1f}" height="{pill_h:.1f}" '
                f'rx="5" ry="5" fill="{bg_hex}" fill-opacity="0.92" stroke="#cbd5e1" stroke-width="0.8"/>'
                f'<text x="{px_x:.1f}" y="{px_y:.1f}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="10.2" font-weight="600" fill="#0f172a">{xml_escape(label)}</text>'
            )

        parts.append("</svg>")
        return "".join(parts)

    @staticmethod
    def _arc_ctrl_point(start_pt, end_pt, rad):
        x1, y1 = start_pt
        x2, y2 = end_pt
        mx = 0.5 * (x1 + x2)
        my = 0.5 * (y1 + y2)
        dx = x2 - x1
        dy = y2 - y1
        return (mx + rad * dy, my - rad * dx)

    def render_to_file(self, map_data, output_path, dpi=150):
        self._ensure_parent_dir(output_path)
        ext = os.path.splitext(output_path)[1].lstrip(".").lower() or "png"
        if ext == "svg":
            with open(output_path, "w", encoding="utf-8") as handle:
                handle.write(self.render_to_svg_string(map_data))
            return output_path

        activities = map_data.get_activities()
        edges = map_data.get_edges()
        starts = map_data.get_start_activities()
        ends = map_data.get_end_activities()
        metric_mode = map_data.get_metric_mode()

        node_specs = self._compute_node_specs(activities, metric_mode)
        layers = self._assign_layers(activities, edges, starts)
        positions = self._compute_positions(layers, activities)

        xs_raw = [pos[0] for pos in positions.values()] or [0.0]
        ys_raw = [pos[1] for pos in positions.values()] or [0.0]
        span_x = max(1.0, (max(xs_raw) - min(xs_raw)) + 4.0)
        span_y = max(1.0, (max(ys_raw) - min(ys_raw)) + 3.5)
        fig_w = max(10.5, min(24.0, span_x * 0.92))
        fig_h = max(6.2, min(16.0, span_y * 0.92))

        fig = Figure(figsize=(fig_w, fig_h), dpi=int(dpi or 150))
        FigureCanvasAgg(fig)
        fig.patch.set_facecolor("white")
        ax = fig.add_subplot(111)
        ax.set_facecolor("white")
        ax.axis("off")

        max_weight = max(
            [map_data.get_edge_weight(stats) for stats in edges.values()] + [1.0]
        )
        placed_boxes = [
            (
                positions[act][0],
                positions[act][1],
                node_specs[act]["w"] * 0.52,
                node_specs[act]["h"] * 0.55,
            )
            for act in activities
            if act in positions
        ]
        placed_labels = []
        extra_bounds_x = []
        extra_bounds_y = []

        # draw start & end connectors first (soft, unobtrusive, capped at top 6 when crowded)
        self._draw_endpoint_connectors(
            ax=ax,
            anchor_key="__START__",
            counts=starts,
            positions=positions,
            node_specs=node_specs,
            is_start=True,
        )
        self._draw_endpoint_connectors(
            ax=ax,
            anchor_key="__END__",
            counts=ends,
            positions=positions,
            node_specs=node_specs,
            is_start=False,
        )

        # sort edges ascending by weight so strongest edges sit on top
        sorted_edges = sorted(
            edges.items(),
            key=lambda item: map_data.get_edge_weight(item[1]),
        )
        for (src, dst), stats in sorted_edges:
            if src not in positions or dst not in positions:
                continue
            sx, sy = positions[src]
            dx, dy = positions[dst]
            sw, sh = node_specs[src]["w"], node_specs[src]["h"]
            dw, dh = node_specs[dst]["w"], node_specs[dst]["h"]
            weight = map_data.get_edge_weight(stats)
            lw = 0.9 + 2.6 * (weight / max_weight if max_weight > 0 else 0.0)
            label = map_data.format_edge_label(stats)

            if src == dst:
                loop_h = sh * 0.5 + 0.65
                arc = patches.FancyArrowPatch(
                    (sx - sw * 0.18, sy + sh * 0.48),
                    (sx + sw * 0.18, sy + sh * 0.48),
                    connectionstyle="arc3,rad=-1.45",
                    arrowstyle="-|>,head_length=5.5,head_width=3.2",
                    linewidth=lw,
                    color="#475569",
                    alpha=0.85,
                    zorder=2,
                )
                ax.add_patch(arc)
                lx, ly = self._nudge_label_position(
                    sx,
                    sy + loop_h + 0.18,
                    placed_labels,
                    placed_boxes,
                )
                placed_labels.append((lx, ly))
                extra_bounds_y.append(ly + 0.35)
                self._draw_edge_label(ax, lx, ly, label, facecolor="#f8fafc", zorder=6)
                continue

            has_reverse = (dst, src) in edges and src != dst
            if self._rankdir == "LR":
                is_backward = dx < sx - 0.1
                is_same_layer = abs(dx - sx) <= 0.1
            else:
                is_backward = dy > sy + 0.1
                is_same_layer = abs(dy - sy) <= 0.1

            start_pt, end_pt, rad = self._compute_edge_ports(
                sx, sy, sw, sh, dx, dy, dw, dh, is_backward, is_same_layer, has_reverse
            )

            arrow = patches.FancyArrowPatch(
                start_pt,
                end_pt,
                connectionstyle=f"arc3,rad={rad:.3f}",
                arrowstyle="-|>,head_length=6.0,head_width=3.5",
                linewidth=lw,
                color="#334155",
                alpha=0.78 if is_backward else 0.86,
                zorder=2,
            )
            ax.add_patch(arrow)

            # place label along curve (stagger bidirectional edges cleanly)
            t_param = 0.5
            if has_reverse:
                t_param = 0.38 if src < dst else 0.62
            px, py = self._point_on_arc(start_pt, end_pt, rad, t_param=t_param)
            if is_backward:
                extra_bounds_x.append(px)
                extra_bounds_y.append(py + (0.45 if rad > 0 else -0.45))

            lx, ly = self._nudge_label_position(px, py, placed_labels, placed_boxes)
            placed_labels.append((lx, ly))
            self._draw_edge_label(ax, lx, ly, label, facecolor="white", zorder=5)

        # draw activity nodes cleanly on top of connectors
        max_act_count = max([info["event_count"] for info in activities.values()] + [1])
        for act, info in activities.items():
            cx, cy = positions[act]
            spec = node_specs[act]
            box_w, box_h = spec["w"], spec["h"]
            ratio = info["event_count"] / max_act_count
            fill_hex = "#dbeafe" if ratio >= 0.55 else ("#eff6ff" if ratio >= 0.2 else "#f8fafc")
            box = patches.FancyBboxPatch(
                (cx - box_w / 2.0, cy - box_h / 2.0),
                box_w,
                box_h,
                boxstyle="round,pad=0.04,rounding_size=0.14",
                facecolor=fill_hex,
                edgecolor="#2563eb",
                linewidth=1.35,
                zorder=4,
            )
            ax.add_patch(box)
            ax.text(
                cx,
                cy,
                spec["label"],
                ha="center",
                va="center",
                fontsize=7.8,
                fontweight="bold",
                color="#0f172a",
                linespacing=1.18,
                zorder=6,
            )

        # draw start / end badges
        if "__START__" in positions:
            stx, sty = positions["__START__"]
            ax.add_patch(patches.Circle((stx, sty), 0.32, facecolor="#16a34a", edgecolor="#15803d", lw=1.4, zorder=4))
            ax.text(stx, sty, "Start", ha="center", va="center", fontsize=8, fontweight="bold", color="white", zorder=6)

        if "__END__" in positions:
            enx, eny = positions["__END__"]
            ax.add_patch(patches.Circle((enx, eny), 0.32, facecolor="#dc2626", edgecolor="#991b1b", lw=1.4, zorder=4))
            ax.text(enx, eny, "End", ha="center", va="center", fontsize=8, fontweight="bold", color="white", zorder=6)

        all_xs = [pos[0] for pos in positions.values()] + extra_bounds_x
        all_ys = [pos[1] for pos in positions.values()] + extra_bounds_y
        max_w = max([s["w"] for s in node_specs.values()] + [1.8])
        max_h = max([s["h"] for s in node_specs.values()] + [0.9])
        ax.set_xlim(min(all_xs) - max_w * 0.75, max(all_xs) + max_w * 0.75)
        ax.set_ylim(min(all_ys) - max_h * 0.95, max(all_ys) + max_h * 0.95)
        ax.set_aspect("equal", adjustable="datalim")

        fig.tight_layout(pad=0.35)
        fig.savefig(output_path, format=ext, bbox_inches="tight", dpi=int(dpi or 150))
        fig.clear()
        return output_path

    @staticmethod
    def _compute_node_specs(activities, metric_mode):
        specs = {}
        for act, info in activities.items():
            wrapped = textwrap.wrap(act, width=18)
            if len(wrapped) > 3:
                wrapped = wrapped[:3]
                wrapped[-1] = wrapped[-1][:15].rstrip() + "..."
            elif not wrapped:
                wrapped = [act]
            count_text = (
                f"{info['case_count']:,} cases"
                if metric_mode == "frequency_case"
                else f"{info['event_count']:,}"
            )
            lines = wrapped + [f"({count_text})"]
            max_chars = max(len(line) for line in lines)
            box_w = max(1.65, min(2.95, 0.42 + max_chars * 0.095))
            box_h = max(0.76, 0.30 + len(lines) * 0.21)
            specs[act] = {
                "label": "\n".join(lines),
                "w": box_w,
                "h": box_h,
            }
        return specs

    def _draw_endpoint_connectors(self, ax, anchor_key, counts, positions, node_specs, is_start):
        if anchor_key not in positions or not counts:
            return
        ax_x, ax_y = positions[anchor_key]
        sorted_items = [
            (act, cnt)
            for act, cnt in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
            if act in positions
        ]
        # when many activities are end/start nodes, show top 6 so dashed connectors stay crisp
        if len(sorted_items) > 10:
            sorted_items = sorted_items[:6]

        badge_r = 0.34
        color = "#16a34a" if is_start else "#dc2626"
        for idx, (act, _cnt) in enumerate(sorted_items):
            nx, ny = positions[act]
            nw = node_specs[act]["w"]
            nh = node_specs[act]["h"]
            if self._rankdir == "LR":
                pt_badge = (ax_x + (badge_r if is_start else -badge_r), ax_y)
                pt_node = (nx - nw * 0.5 if is_start else nx + nw * 0.5, ny)
            else:
                pt_badge = (ax_x, ax_y + (-badge_r if is_start else badge_r))
                pt_node = (nx, ny + nh * 0.5 if is_start else ny - nh * 0.5)

            start_pt, end_pt = (pt_badge, pt_node) if is_start else (pt_node, pt_badge)
            rad = 0.12 if idx % 2 == 0 else -0.12
            arrow = patches.FancyArrowPatch(
                start_pt,
                end_pt,
                connectionstyle=f"arc3,rad={rad}",
                arrowstyle="-|>,head_length=5.0,head_width=3.0",
                linewidth=1.0,
                linestyle="dashed",
                color=color,
                alpha=0.45,
                zorder=1,
            )
            ax.add_patch(arrow)

    def _compute_edge_ports(
        self, sx, sy, sw, sh, dx, dy, dw, dh, is_backward, is_same_layer, has_reverse
    ):
        if self._rankdir == "LR":
            if is_backward:
                arc_sign = 1.0 if sy >= 0 else -1.0
                port_y_s = sy + arc_sign * sh * 0.5
                port_y_d = dy + arc_sign * dh * 0.5
                span = abs(dx - sx)
                rad = (0.38 + min(0.25, span * 0.02)) * (-arc_sign)
                return (sx, port_y_s), (dx, port_y_d), rad
            if is_same_layer:
                side = 1.0 if sx >= 0 else -1.0
                start_pt = (sx + side * sw * 0.5, sy)
                end_pt = (dx + side * dw * 0.5, dy)
                rad = 0.35 if dy < sy else -0.35
                return start_pt, end_pt, rad
            y_shift = 0.08 * sh if (has_reverse and dy <= sy) else (-0.08 * sh if has_reverse else 0.0)
            start_pt = (sx + sw * 0.5, sy + y_shift)
            end_pt = (dx - dw * 0.5, dy + y_shift)
            rad = 0.16 if has_reverse else 0.06
            return start_pt, end_pt, rad

        # Top-to-Bottom layout
        if is_backward:
            arc_sign = 1.0 if sx >= 0 else -1.0
            port_x_s = sx + arc_sign * sw * 0.5
            port_x_d = dx + arc_sign * dw * 0.5
            span = abs(dy - sy)
            rad = (0.38 + min(0.25, span * 0.02)) * arc_sign
            return (port_x_s, sy), (port_x_d, dy), rad
        if is_same_layer:
            side = 1.0 if sy <= 0 else -1.0
            start_pt = (sx, sy + side * sh * 0.5)
            end_pt = (dx, dy + side * dh * 0.5)
            rad = 0.35 if dx > sx else -0.35
            return start_pt, end_pt, rad
        x_shift = 0.08 * sw if (has_reverse and dx >= sx) else (-0.08 * sw if has_reverse else 0.0)
        start_pt = (sx + x_shift, sy - sh * 0.5)
        end_pt = (dx + x_shift, dy + dh * 0.5)
        rad = 0.16 if has_reverse else 0.06
        return start_pt, end_pt, rad

    @staticmethod
    def _point_on_arc(start_pt, end_pt, rad, t_param=0.5):
        """approximate a point at t_param along Matplotlib's arc3(rad) quadratic curve."""
        x1, y1 = start_pt
        x2, y2 = end_pt
        mx = 0.5 * (x1 + x2)
        my = 0.5 * (y1 + y2)
        dx = x2 - x1
        dy = y2 - y1
        cx = mx + rad * dy
        cy = my - rad * dx
        one_minus_t = 1.0 - t_param
        px = (one_minus_t ** 2) * x1 + 2.0 * one_minus_t * t_param * cx + (t_param ** 2) * x2
        py = (one_minus_t ** 2) * y1 + 2.0 * one_minus_t * t_param * cy + (t_param ** 2) * y2
        return px, py

    @staticmethod
    def _nudge_label_position(x, y, placed_labels, placed_boxes):
        """nudge label coordinates so adjacent labels and node boxes don't overlap."""
        best_x, best_y = x, y
        offsets = [
            (0.0, 0.0),
            (0.0, 0.34),
            (0.0, -0.34),
            (0.45, 0.28),
            (-0.45, -0.28),
            (0.0, 0.65),
            (0.0, -0.65),
        ]
        for ox, oy in offsets:
            cand_x = x + ox
            cand_y = y + oy
            in_box = any(
                abs(cand_x - bx) < (bw + 0.42) and abs(cand_y - by) < (bh + 0.22)
                for bx, by, bw, bh in placed_boxes
            )
            near_label = any(
                abs(cand_x - lx) < 0.72 and abs(cand_y - ly) < 0.30
                for lx, ly in placed_labels
            )
            if not in_box and not near_label:
                return cand_x, cand_y
        return best_x, best_y

    @staticmethod
    def _draw_edge_label(ax, x, y, label, facecolor="white", zorder=5):
        ax.text(
            x,
            y,
            label,
            ha="center",
            va="center",
            fontsize=7.2,
            color="#0f172a",
            bbox=dict(
                boxstyle="round,pad=0.16",
                facecolor=facecolor,
                edgecolor="#cbd5e1",
                alpha=0.92,
                lw=0.6,
            ),
            zorder=zorder,
        )

    def _assign_layers(self, activities, edges, starts):
        """assign BFS topological depth layers starting from start activities."""
        adj = defaultdict(list)
        for src, dst in edges:
            if src != dst:
                adj[src].append(dst)

        layer_map = {}
        seeds = sorted(starts.keys()) or sorted(activities.keys())
        queue = deque()
        for act in seeds:
            if act in activities:
                layer_map[act] = 1
                queue.append(act)

        while queue:
            curr = queue.popleft()
            curr_layer = layer_map[curr]
            for nxt in sorted(adj.get(curr, [])):
                if nxt not in layer_map:
                    layer_map[nxt] = curr_layer + 1
                    queue.append(nxt)

        for act in sorted(activities.keys()):
            if act not in layer_map:
                layer_map[act] = 1

        max_layer = max(layer_map.values(), default=1)
        layered = defaultdict(list)
        layered[0].append("__START__")
        for act, lvl in layer_map.items():
            layered[lvl].append(act)
        layered[max_layer + 1].append("__END__")

        for lvl in layered:
            layered[lvl].sort(key=lambda name: -activities[name]["event_count"] if name in activities else 0)
        return layered

    def _compute_positions(self, layers, activities):
        positions = {}
        layer_gap = 4.5 if self._rankdir == "LR" else 2.5
        lane_gap = 2.05 if self._rankdir == "LR" else 3.8

        for lvl, nodes in sorted(layers.items()):
            count = len(nodes)
            offset = (count - 1) / 2.0
            for idx, node in enumerate(nodes):
                lane_coord = (offset - idx) * lane_gap
                layer_coord = lvl * layer_gap
                if self._rankdir == "LR":
                    positions[node] = (layer_coord, lane_coord)
                else:
                    positions[node] = (-lane_coord, -layer_coord)
        return positions


class ProcessMapRendererFactory:
    """selects the appropriate polymorphic BaseProcessMapRenderer implementation."""

    @staticmethod
    def create_renderer(preferred="Auto", rankdir="LR"):
        choice = str(preferred or "Auto").strip()
        graphviz = GraphvizProcessMapRenderer(rankdir=rankdir)
        fallback = MatplotlibProcessMapRenderer(rankdir=rankdir)

        if choice == "Built-in Layered":
            return fallback
        if choice in ("Graphviz", "PM4Py Graphviz"):
            return graphviz if graphviz.is_available() else fallback
        return graphviz if graphviz.is_available() else fallback
