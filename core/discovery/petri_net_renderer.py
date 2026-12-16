# polymorphic petri net renderers supporting both pm4py graphviz and a sugiyama-style matplotlib renderer
# separates isolated transitions, straightens long corridors via monotone cubic bezier routing,
# fans entry/exit ports on high-degree places, and computes exact post-routing bounds (zero clipping)

from abc import ABC, abstractmethod
from collections import defaultdict
import math
import os
import shutil
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.backends.backend_agg  # noqa: F401
import matplotlib.backends.backend_svg  # noqa: F401
import matplotlib.patches as patches
from matplotlib.path import Path
import matplotlib.pyplot as plt


class BasePetriNetRenderer(ABC):
    """abstract base class for rendering a discovered petri net to png or svg."""

    # constructor
    def __init__(self, rankdir="LR"):
        normalized_dir = str(rankdir).strip().upper()
        if normalized_dir not in ("LR", "TB"):
            normalized_dir = "LR"
        # attributes
        self._rankdir = normalized_dir

    # getters
    def get_rankdir(self):
        return self._rankdir

    @abstractmethod
    def get_renderer_name(self):
        """return a readable name for this renderer backend."""

    @abstractmethod
    def is_available(self):
        """return True if this renderer's external dependencies are available."""

    # methods
    @abstractmethod
    def render_to_file(self, discovery_result, output_path, dpi=None):
        """render the petri net and markings to output_path (.png or .svg)."""


class GraphvizPetriNetRenderer(BasePetriNetRenderer):
    """uses pm4py's graphviz renderer with clean spacing attributes when 'dot' is installed."""

    # getters
    def get_renderer_name(self):
        return f"PM4Py Graphviz ({self._rankdir})"

    def is_available(self):
        return shutil.which("dot") is not None

    # methods
    def render_to_file(self, discovery_result, output_path, dpi=None):
        if not self.is_available():
            raise RuntimeError(
                "Graphviz 'dot' executable is not installed on PATH."
            )

        from pm4py.visualization.petri_net import visualizer as pn_visualizer

        petri_net = discovery_result.get_petri_net()
        initial_marking = discovery_result.get_initial_marking()
        final_marking = discovery_result.get_final_marking()

        output_format = os.path.splitext(output_path)[1].lstrip(".").lower() or "png"
        parameters = {
            pn_visualizer.Variants.WO_DECORATION.value.Parameters.FORMAT: output_format,
            "bgcolor": "white",
            "rankdir": self._rankdir,
        }
        gviz = pn_visualizer.apply(
            petri_net,
            initial_marking,
            final_marking,
            parameters=parameters,
        )

        gviz.attr(
            rankdir=self._rankdir,
            splines="spline",
            nodesep="0.65",
            ranksep="0.95",
            pad="0.45",
            overlap="false",
            fontname="Helvetica",
        )
        gviz.attr("node", fontname="Helvetica", fontsize="10")
        gviz.attr("edge", color="#334155", arrowsize="0.8")

        parent_dir = os.path.dirname(os.path.abspath(output_path))
        if parent_dir and not os.path.exists(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)

        pn_visualizer.save(gviz, output_path)
        return output_path


class MatplotlibPetriNetRenderer(BasePetriNetRenderer):
    """built-in sugiyama layered petri net renderer using matplotlib.

    separates isolated 0-degree nodes, breaks cycles, straightens long-span corridors,
    routes curves with monotone-clamped cubic splines, fans ports on high-degree places,
    and fits the canvas tightly around all nodes and outer loop curves with zero clipping.
    """

    # constructor
    def __init__(self, rankdir="LR"):
        super().__init__(rankdir=rankdir)

    # getters
    def get_renderer_name(self):
        return f"Built-in Layered ({self._rankdir})"

    def is_available(self):
        return True

    # methods
    def render_to_file(self, discovery_result, output_path, dpi=None):
        petri_net = discovery_result.get_petri_net()
        initial_marking = discovery_result.get_initial_marking()
        final_marking = discovery_result.get_final_marking()

        places = list(petri_net.places)
        transitions = list(petri_net.transitions)
        arcs = list(petri_net.arcs)
        all_nodes = places + transitions

        place_labels = self._build_clean_place_labels(
            places,
            initial_marking,
            final_marking,
        )
        node_sizes = self._compute_node_sizes(places, transitions)

        # partition nodes into connected (degree > 0) vs isolated (degree == 0)
        connected_set = set()
        for arc in arcs:
            connected_set.add(arc.source)
            connected_set.add(arc.target)
        # keep initial/final marking places inside the main graph even if disconnected
        for place in places:
            if initial_marking.get(place, 0) > 0 or final_marking.get(place, 0) > 0:
                connected_set.add(place)

        connected_places = [place for place in places if place in connected_set]
        connected_transitions = [t for t in transitions if t in connected_set]
        isolated_nodes = [
            node for node in all_nodes if node not in connected_set
        ]
        isolated_nodes.sort(
            key=lambda node: str(getattr(node, "label", None) or getattr(node, "name", ""))
        )

        # run sugiyama layout on connected subgraph only
        layout_data = self._compute_sugiyama_layout(
            places=connected_places,
            transitions=connected_transitions,
            arcs=arcs,
            initial_marking=initial_marking,
            final_marking=final_marking,
        )

        positions = layout_data["positions"]
        forward_routes = layout_data["forward_routes"]
        back_arcs = layout_data["back_arcs"]
        same_layer_arcs = layout_data["same_layer_arcs"]

        # transform coordinates if Top-to-Bottom direction is selected
        if self._rankdir == "TB":
            positions = {
                node: (y_val, -x_val)
                for node, (x_val, y_val) in positions.items()
            }

        # precompute outer back-edge cubic curves so their bounds are never clipped
        back_curves = self._compute_back_arc_curves(
            back_arcs=back_arcs,
            positions=positions,
            node_sizes=node_sizes,
        )

        # compute bounds from connected nodes, dummy waypoints, and back-edge control points
        bounds_points = []
        for node, (cx, cy) in positions.items():
            if isinstance(node, tuple):
                bounds_points.append((cx, cy))
            else:
                width, height, _shape = node_sizes[node]
                bounds_points.append((cx - width / 2.0, cy - height / 2.0))
                bounds_points.append((cx + width / 2.0, cy + height / 2.0))

        for curve in back_curves:
            bounds_points.extend(curve["points"])

        # place isolated 0-degree nodes in a compact horizontal grid below the main graph
        isolated_header_pos = None
        if isolated_nodes:
            if bounds_points:
                base_x_min = min(pt[0] for pt in bounds_points)
                base_x_max = max(pt[0] for pt in bounds_points)
                base_y_min = min(pt[1] for pt in bounds_points)
                center_x = (base_x_min + base_x_max) / 2.0
            else:
                center_x = 0.0
                base_y_min = 0.0

            cols = min(6, max(1, len(isolated_nodes)))
            col_step = 2.95
            row_step = 1.45
            grid_start_x = center_x - ((cols - 1) * col_step) / 2.0
            grid_top_y = base_y_min - 2.1

            isolated_header_pos = (center_x, grid_top_y + 0.85)
            bounds_points.append((center_x, grid_top_y + 1.05))

            for idx, node in enumerate(isolated_nodes):
                row_idx = idx // cols
                col_idx = idx % cols
                nx = grid_start_x + col_idx * col_step
                ny = grid_top_y - row_idx * row_step
                positions[node] = (nx, ny)
                width, height, _shape = node_sizes[node]
                bounds_points.append((nx - width / 2.0, ny - height / 2.0))
                bounds_points.append((nx + width / 2.0, ny + height / 2.0))

        if bounds_points:
            x_min = min(pt[0] for pt in bounds_points) - 1.5
            x_max = max(pt[0] for pt in bounds_points) + 1.5
            y_min = min(pt[1] for pt in bounds_points) - 1.4
            y_max = max(pt[1] for pt in bounds_points) + 1.4
        else:
            x_min, x_max, y_min, y_max = -3.0, 3.0, -2.0, 2.0

        x_span = max(x_max - x_min, 4.0)
        y_span = max(y_max - y_min, 3.0)

        inches_per_unit = 0.72
        if x_span * inches_per_unit > 42.0:
            inches_per_unit = 42.0 / x_span
        if y_span * inches_per_unit > 30.0:
            inches_per_unit = min(inches_per_unit, 30.0 / y_span)
        inches_per_unit = max(0.34, inches_per_unit)

        fig_width = max(10.0, x_span * inches_per_unit + 1.2)
        fig_height = max(5.5, y_span * inches_per_unit + 1.6)
        transition_fontsize = max(6.2, min(9.5, inches_per_unit * 12.2))
        place_fontsize = max(5.8, min(8.2, inches_per_unit * 10.5))

        render_dpi = int(dpi) if dpi is not None else 140
        figure, axis = plt.subplots(figsize=(fig_width, fig_height), dpi=render_dpi)
        figure.patch.set_facecolor("white")
        axis.set_facecolor("white")

        # 1. draw forward routed arcs with fanned ports and monotone cubic splines
        self._draw_forward_routes(
            axis=axis,
            forward_routes=forward_routes,
            positions=positions,
            node_sizes=node_sizes,
        )

        # 2. draw same-layer arcs
        self._draw_same_layer_arcs(
            axis=axis,
            same_layer_arcs=same_layer_arcs,
            positions=positions,
        )

        # 3. draw precomputed outer loop back-edges
        for curve in back_curves:
            p0, p1, p2, p3 = curve["points"]
            self._draw_cubic_arrow(
                axis=axis,
                p0=p0,
                p1=p1,
                p2=p2,
                p3=p3,
                color="#D97706",
                linestyle="--",
                linewidth=1.2,
            )

        # 4. draw places & transitions on top
        self._draw_places(
            axis=axis,
            places=places,
            positions=positions,
            place_labels=place_labels,
            initial_marking=initial_marking,
            final_marking=final_marking,
            label_fontsize=place_fontsize,
        )
        self._draw_transitions(
            axis=axis,
            transitions=transitions,
            positions=positions,
            node_sizes=node_sizes,
            label_fontsize=transition_fontsize,
        )

        if isolated_header_pos is not None:
            axis.text(
                isolated_header_pos[0],
                isolated_header_pos[1],
                f"Unconnected transitions ({len(isolated_nodes)} with no discovered arcs)",
                ha="center",
                va="center",
                fontsize=max(7.5, place_fontsize + 0.8),
                fontstyle="italic",
                color="#64748B",
                zorder=5,
            )

        title_text = (
            f"{discovery_result.get_algorithm_name()} — {discovery_result.get_dataset_label()} "
            f"({len(places)} places, {len(transitions)} transitions, {len(arcs)} arcs)"
        )
        axis.set_title(title_text, fontsize=12, fontweight="bold", pad=12, color="#0F172A")
        self._add_legend(axis)

        axis.set_xlim(x_min, x_max)
        axis.set_ylim(y_min, y_max)
        axis.set_aspect("equal")
        axis.axis("off")

        parent_dir = os.path.dirname(os.path.abspath(output_path))
        if parent_dir and not os.path.exists(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)

        figure.savefig(output_path, bbox_inches="tight", facecolor="white", dpi=render_dpi)
        plt.close(figure)
        return output_path

    @staticmethod
    def _build_clean_place_labels(places, initial_marking, final_marking):
        """shorten long alpha-miner set-tuple place names into concise p1, p2, ... labels."""
        labels = {}
        counter = 1
        sorted_places = sorted(places, key=lambda place: str(place.name))

        for place in sorted_places:
            raw_name = str(place.name)
            if initial_marking.get(place, 0) > 0 and len(raw_name) > 14:
                labels[place] = "start"
            elif final_marking.get(place, 0) > 0 and len(raw_name) > 14:
                labels[place] = "end"
            elif len(raw_name) <= 12 and "{" not in raw_name:
                labels[place] = raw_name
            else:
                labels[place] = f"p{counter}"
                counter += 1
        return labels

    @staticmethod
    def _compute_node_sizes(places, transitions):
        """return (width, height, shape) geometry for each petri net node."""
        sizes = {}
        for place in places:
            sizes[place] = (0.74, 0.74, "circle")

        for transition in transitions:
            if transition.label is None:
                sizes[transition] = (0.32, 0.84, "tau")
            else:
                wrapped = textwrap.fill(str(transition.label), width=16)
                lines = wrapped.splitlines()
                max_chars = max(len(line) for line in lines) if lines else 6
                box_width = max(1.65, min(2.55, 0.135 * max_chars + 0.50))
                box_height = max(0.76, 0.35 * len(lines) + 0.30)
                sizes[transition] = (box_width, box_height, "box")
        return sizes

    def _compute_sugiyama_layout(
        self,
        places,
        transitions,
        arcs,
        initial_marking,
        final_marking,
    ):
        """compute layered coordinates with virtual waypoints, crossing minimization, and straight corridors."""
        all_nodes = places + transitions
        if not all_nodes:
            return {
                "positions": {},
                "forward_routes": [],
                "back_arcs": [],
                "same_layer_arcs": [],
            }

        node_set = set(all_nodes)
        active_arcs = [
            arc for arc in arcs if arc.source in node_set and arc.target in node_set
        ]

        outgoing = defaultdict(list)
        incoming = defaultdict(list)
        for arc in active_arcs:
            outgoing[arc.source].append(arc.target)
            incoming[arc.target].append(arc.source)

        def node_sort_key(node):
            is_place = node in places
            label = getattr(node, "label", None) or getattr(node, "name", "")
            return (0 if is_place else 1, str(label))

        for node in all_nodes:
            outgoing[node].sort(key=node_sort_key)

        # step 1: classify back-edges via iterative DFS starting from initial marking
        start_nodes = [place for place in places if initial_marking.get(place, 0) > 0]
        start_nodes += [
            node for node in sorted(all_nodes, key=node_sort_key)
            if not incoming[node] and node not in start_nodes
        ]
        for node in sorted(all_nodes, key=node_sort_key):
            if node not in start_nodes:
                start_nodes.append(node)

        visit_state = {}
        back_edge_set = set()

        for root in start_nodes:
            if visit_state.get(root, 0) != 0:
                continue
            stack = [(root, 0)]
            visit_state[root] = 1
            while stack:
                current, child_index = stack[-1]
                neighbors = outgoing[current]
                if child_index < len(neighbors):
                    stack[-1] = (current, child_index + 1)
                    neighbor = neighbors[child_index]
                    state = visit_state.get(neighbor, 0)
                    if state == 0:
                        visit_state[neighbor] = 1
                        stack.append((neighbor, 0))
                    elif state == 1:
                        back_edge_set.add((current, neighbor))
                else:
                    visit_state[current] = 2
                    stack.pop()

        dag_out = defaultdict(list)
        dag_in = defaultdict(list)
        for arc in active_arcs:
            if (arc.source, arc.target) not in back_edge_set and arc.source != arc.target:
                dag_out[arc.source].append(arc.target)
                dag_in[arc.target].append(arc.source)

        # step 2: longest-path layer assignment on forward DAG
        in_degree = {node: len(dag_in[node]) for node in all_nodes}
        topo_order = []
        ready = [node for node in all_nodes if in_degree[node] == 0]
        ready.sort(key=node_sort_key)

        while ready:
            node = ready.pop(0)
            topo_order.append(node)
            for neighbor in dag_out[node]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    ready.append(neighbor)

        for node in all_nodes:
            if node not in topo_order:
                topo_order.append(node)

        layer_of = {node: 0 for node in all_nodes}
        for node in topo_order:
            for neighbor in dag_out[node]:
                if layer_of[neighbor] < layer_of[node] + 1:
                    layer_of[neighbor] = layer_of[node] + 1

        # pull zero-indegree non-initial nodes rightwards closer to their children
        initial_set = {place for place in places if initial_marking.get(place, 0) > 0}
        for node in reversed(topo_order):
            if node not in initial_set and not dag_in[node] and dag_out[node]:
                layer_of[node] = max(0, min(layer_of[child] for child in dag_out[node]) - 1)

        final_places = [place for place in places if final_marking.get(place, 0) > 0]
        if final_places:
            max_layer = max(layer_of.values(), default=0)
            for final_place in final_places:
                if layer_of[final_place] < max_layer:
                    layer_of[final_place] = max_layer

        # step 3: insert virtual waypoint nodes for long forward edges (span > 1)
        layer_nodes = defaultdict(list)
        for node in all_nodes:
            layer_nodes[layer_of[node]].append(node)

        virtual_adj_out = defaultdict(list)
        virtual_adj_in = defaultdict(list)
        dummy_endpoints = {}  # dummy_id -> (src_node, dst_node, fraction_t)
        forward_routes = []
        back_arcs = []
        same_layer_arcs = []
        dummy_counter = 0

        for arc in active_arcs:
            src, dst = arc.source, arc.target
            if src == dst or layer_of[dst] < layer_of[src]:
                back_arcs.append(arc)
                continue
            if layer_of[dst] == layer_of[src]:
                same_layer_arcs.append(arc)
                continue

            span = layer_of[dst] - layer_of[src]
            if span == 1:
                virtual_adj_out[src].append(dst)
                virtual_adj_in[dst].append(src)
                forward_routes.append([src, dst])
            else:
                route = [src]
                prev_node = src
                for step_k, mid_layer in enumerate(range(layer_of[src] + 1, layer_of[dst]), start=1):
                    dummy_id = ("__dummy__", dummy_counter)
                    dummy_counter += 1
                    dummy_endpoints[dummy_id] = (src, dst, step_k / float(span))
                    layer_nodes[mid_layer].append(dummy_id)
                    virtual_adj_out[prev_node].append(dummy_id)
                    virtual_adj_in[dummy_id].append(prev_node)
                    route.append(dummy_id)
                    prev_node = dummy_id
                virtual_adj_out[prev_node].append(dst)
                virtual_adj_in[dst].append(prev_node)
                route.append(dst)
                forward_routes.append(route)

        # step 4: barycenter crossing minimization (12 sweeps)
        sorted_layers = sorted(layer_nodes.keys())
        for layer_idx in sorted_layers:
            layer_nodes[layer_idx].sort(
                key=lambda item: (
                    1 if isinstance(item, tuple) else 0,
                    str(getattr(item, "label", None) or getattr(item, "name", item)),
                )
            )

        order_index = {}
        for layer_idx in sorted_layers:
            for pos_idx, item in enumerate(layer_nodes[layer_idx]):
                order_index[item] = float(pos_idx)

        for _sweep in range(12):
            for layer_idx in sorted_layers[1:]:
                def forward_barycenter(item):
                    preds = virtual_adj_in.get(item, [])
                    if not preds:
                        return order_index[item]
                    return sum(order_index[p] for p in preds) / len(preds)

                layer_nodes[layer_idx].sort(key=forward_barycenter)
                for pos_idx, item in enumerate(layer_nodes[layer_idx]):
                    order_index[item] = float(pos_idx)

            for layer_idx in reversed(sorted_layers[:-1]):
                def backward_barycenter(item):
                    succs = virtual_adj_out.get(item, [])
                    if not succs:
                        return order_index[item]
                    return sum(order_index[s] for s in succs) / len(succs)

                layer_nodes[layer_idx].sort(key=backward_barycenter)
                for pos_idx, item in enumerate(layer_nodes[layer_idx]):
                    order_index[item] = float(pos_idx)

        # step 5: compact spacing + corridor-straightening coordinate polishing
        x_spacing = 3.10
        real_node_gap = 1.48
        mixed_gap = 0.96
        dummy_gap = 0.42

        def pair_gap(prev_item, curr_item):
            prev_dummy = isinstance(prev_item, tuple)
            curr_dummy = isinstance(curr_item, tuple)
            if prev_dummy and curr_dummy:
                return dummy_gap
            if prev_dummy or curr_dummy:
                return mixed_gap
            return real_node_gap

        y_coords = {}
        for layer_idx in sorted_layers:
            items = layer_nodes[layer_idx]
            offsets = [0.0]
            for idx in range(1, len(items)):
                offsets.append(offsets[-1] + pair_gap(items[idx - 1], items[idx]))

            center_offset = offsets[-1] / 2.0 if offsets else 0.0
            for item, raw_y in zip(items, offsets):
                y_coords[item] = center_offset - raw_y

        def enforce_layer_gaps(items, desired_values):
            for idx in range(1, len(items)):
                min_gap = pair_gap(items[idx - 1], items[idx])
                if desired_values[idx] > desired_values[idx - 1] - min_gap:
                    desired_values[idx] = desired_values[idx - 1] - min_gap
            mid_val = (desired_values[0] + desired_values[-1]) / 2.0 if desired_values else 0.0
            for item, val in zip(items, desired_values):
                y_coords[item] = val - mid_val

        # 6 alternating alignment passes; pull dummy chains toward straight lines between src & dst
        for _pass in range(6):
            for layer_idx in sorted_layers[1:]:
                items = layer_nodes[layer_idx]
                desired = []
                for item in items:
                    if isinstance(item, tuple):
                        src, dst, frac = dummy_endpoints[item]
                        straight_y = (1.0 - frac) * y_coords[src] + frac * y_coords[dst]
                        desired.append(0.85 * straight_y + 0.15 * y_coords[item])
                    else:
                        neighbors = virtual_adj_in.get(item, []) + virtual_adj_out.get(item, [])
                        if neighbors:
                            avg_y = sum(y_coords[n] for n in neighbors) / len(neighbors)
                            desired.append(0.65 * avg_y + 0.35 * y_coords[item])
                        else:
                            desired.append(y_coords[item])
                enforce_layer_gaps(items, desired)

            for layer_idx in reversed(sorted_layers[:-1]):
                items = layer_nodes[layer_idx]
                desired = []
                for item in items:
                    if isinstance(item, tuple):
                        src, dst, frac = dummy_endpoints[item]
                        straight_y = (1.0 - frac) * y_coords[src] + frac * y_coords[dst]
                        desired.append(0.85 * straight_y + 0.15 * y_coords[item])
                    else:
                        neighbors = virtual_adj_in.get(item, []) + virtual_adj_out.get(item, [])
                        if neighbors:
                            avg_y = sum(y_coords[n] for n in neighbors) / len(neighbors)
                            desired.append(0.65 * avg_y + 0.35 * y_coords[item])
                        else:
                            desired.append(y_coords[item])
                enforce_layer_gaps(items, desired)

        positions = {}
        for layer_idx in sorted_layers:
            x_val = layer_idx * x_spacing
            for item in layer_nodes[layer_idx]:
                positions[item] = (x_val, y_coords[item])

        return {
            "positions": positions,
            "forward_routes": forward_routes,
            "back_arcs": back_arcs,
            "same_layer_arcs": same_layer_arcs,
        }

    def _port_offset(self, node, node_sizes, side):
        """return base (dx, dy) anchor offset from node center to its edge port."""
        width, height, shape = node_sizes[node]
        if shape == "circle":
            radius = width / 2.0
            if side == "right":
                return (radius, 0.0)
            if side == "left":
                return (-radius, 0.0)
            if side == "top":
                return (0.0, radius)
            return (0.0, -radius)

        half_w = width / 2.0
        half_h = height / 2.0
        if side == "right":
            return (half_w, 0.0)
        if side == "left":
            return (-half_w, 0.0)
        if side == "top":
            return (0.0, half_h)
        return (0.0, -half_h)

    def _compute_fanned_ports(self, forward_routes, positions, node_sizes):
        """distribute multiple arcs touching the same node side across a clean angular/linear fan."""
        exit_side = "right" if self._rankdir == "LR" else "bottom"
        enter_side = "left" if self._rankdir == "LR" else "top"

        exit_groups = defaultdict(list)
        enter_groups = defaultdict(list)

        for route_idx, route in enumerate(forward_routes):
            src_node = route[0]
            dst_node = route[-1]
            next_pt = positions[route[1]]
            prev_pt = positions[route[-2]]
            exit_groups[src_node].append((route_idx, next_pt))
            enter_groups[dst_node].append((route_idx, prev_pt))

        exit_points = {}
        enter_points = {}

        def assign_fan(groups, side, output_map):
            for node, entries in groups.items():
                cx, cy = positions[node]
                width, height, shape = node_sizes[node]
                count = len(entries)

                # sort by perpendicular coordinate of neighbor so ports never cross
                if self._rankdir == "LR":
                    entries.sort(key=lambda item: item[1][1])
                else:
                    entries.sort(key=lambda item: item[1][0])

                for rank, (route_idx, _pt) in enumerate(entries):
                    t = 0.0 if count == 1 else ((rank / float(count - 1)) - 0.5) * 2.0

                    if shape == "circle":
                        radius = width / 2.0
                        max_angle = math.radians(55.0)
                        angle = t * max_angle
                        if side == "right":
                            px = cx + radius * math.cos(angle)
                            py = cy + radius * math.sin(angle)
                        elif side == "left":
                            px = cx - radius * math.cos(angle)
                            py = cy + radius * math.sin(angle)
                        elif side == "bottom":
                            px = cx + radius * math.sin(angle)
                            py = cy - radius * math.cos(angle)
                        else:
                            px = cx + radius * math.sin(angle)
                            py = cy + radius * math.cos(angle)
                    else:
                        half_w = width / 2.0
                        half_h = height / 2.0
                        if side == "right":
                            px = cx + half_w
                            py = cy + t * (half_h * 0.70)
                        elif side == "left":
                            px = cx - half_w
                            py = cy + t * (half_h * 0.70)
                        elif side == "bottom":
                            px = cx + t * (half_w * 0.70)
                            py = cy - half_h
                        else:
                            px = cx + t * (half_w * 0.70)
                            py = cy + half_h

                    output_map[route_idx] = (px, py)

        assign_fan(exit_groups, exit_side, exit_points)
        assign_fan(enter_groups, enter_side, enter_points)
        return exit_points, enter_points

    def _draw_forward_routes(self, axis, forward_routes, positions, node_sizes):
        """draw smooth non-wavy curves connecting each forward edge through its waypoints."""
        exit_points, enter_points = self._compute_fanned_ports(
            forward_routes=forward_routes,
            positions=positions,
            node_sizes=node_sizes,
        )

        for route_idx, route in enumerate(forward_routes):
            points = [exit_points[route_idx]]
            for mid_node in route[1:-1]:
                points.append(positions[mid_node])
            points.append(enter_points[route_idx])

            self._draw_smooth_polyline_arrow(
                axis=axis,
                points=points,
                color="#475569",
                linestyle="-",
                linewidth=1.18,
                alpha=0.86,
            )

    @staticmethod
    def _draw_same_layer_arcs(axis, same_layer_arcs, positions):
        """draw arcs connecting two nodes in the same layer with a gentle side curve."""
        for arc in same_layer_arcs:
            if arc.source not in positions or arc.target not in positions:
                continue
            start = positions[arc.source]
            end = positions[arc.target]
            arrow = patches.FancyArrowPatch(
                start,
                end,
                connectionstyle="arc3,rad=0.32",
                arrowstyle="-|>,head_length=6.0,head_width=3.5",
                color="#64748B",
                linewidth=1.15,
                shrinkA=20,
                shrinkB=20,
                alpha=0.85,
                zorder=1,
            )
            axis.add_patch(arrow)

    def _compute_back_arc_curves(self, back_arcs, positions, node_sizes):
        """compute outer staggered cubic bezier lanes for loop/back edges before final bounds."""
        if not back_arcs:
            return []

        real_positions = [
            pos for node, pos in positions.items() if not isinstance(node, tuple)
        ]
        if not real_positions:
            return []

        inner_y_top = max(p[1] for p in real_positions)
        inner_y_bottom = min(p[1] for p in real_positions)
        inner_x_left = min(p[0] for p in real_positions)
        inner_x_right = max(p[0] for p in real_positions)

        sorted_back = sorted(
            [arc for arc in back_arcs if arc.source in positions and arc.target in positions],
            key=lambda arc: abs(positions[arc.source][0] - positions[arc.target][0]),
        )

        curves = []
        for index, arc in enumerate(sorted_back):
            src_pos = positions[arc.source]
            dst_pos = positions[arc.target]

            if arc.source == arc.target:
                cx, cy = src_pos
                w, h, _ = node_sizes[arc.source]
                loop_h = h / 2.0 + 0.65
                pts = [
                    (cx + w * 0.25, cy + h / 2.0),
                    (cx + w * 0.45, cy + loop_h),
                    (cx - w * 0.45, cy + loop_h),
                    (cx - w * 0.25, cy + h / 2.0),
                ]
                curves.append({"points": pts})
                continue

            lane_rank = (index // 2) + 1
            use_upper = (index % 2 == 0)

            if self._rankdir == "LR":
                side = "top" if use_upper else "bottom"
                src_dx, src_dy = self._port_offset(arc.source, node_sizes, side)
                dst_dx, dst_dy = self._port_offset(arc.target, node_sizes, side)
                p0 = (src_pos[0] + src_dx, src_pos[1] + src_dy)
                p3 = (dst_pos[0] + dst_dx, dst_pos[1] + dst_dy)

                if use_upper:
                    lane_y = inner_y_top + 1.05 + (lane_rank - 1) * 0.42
                else:
                    lane_y = inner_y_bottom - 1.05 - (lane_rank - 1) * 0.42

                p1 = (p0[0], lane_y)
                p2 = (p3[0], lane_y)
            else:
                side = "right" if use_upper else "left"
                src_dx, src_dy = self._port_offset(arc.source, node_sizes, side)
                dst_dx, dst_dy = self._port_offset(arc.target, node_sizes, side)
                p0 = (src_pos[0] + src_dx, src_pos[1] + src_dy)
                p3 = (dst_pos[0] + dst_dx, dst_pos[1] + dst_dy)

                if use_upper:
                    lane_x = inner_x_right + 1.25 + (lane_rank - 1) * 0.45
                else:
                    lane_x = inner_x_left - 1.25 - (lane_rank - 1) * 0.45

                p1 = (lane_x, p0[1])
                p2 = (lane_x, p3[1])

            curves.append({"points": [p0, p1, p2, p3]})

        return curves

    @staticmethod
    def _monotone_slopes(coords_primary, coords_perp):
        """compute Fritsch-Carlson monotone-clamped slopes d(perp)/d(primary) for smooth splines."""
        n = len(coords_primary)
        secants = []
        for idx in range(n - 1):
            dp = coords_primary[idx + 1] - coords_primary[idx]
            if abs(dp) < 1e-6:
                secants.append(0.0)
            else:
                secants.append((coords_perp[idx + 1] - coords_perp[idx]) / dp)

        slopes = [0.0] * n
        slopes[0] = secants[0]
        slopes[-1] = secants[-1]
        for idx in range(1, n - 1):
            if secants[idx - 1] * secants[idx] <= 0.0:
                slopes[idx] = 0.0
            else:
                slopes[idx] = 0.5 * (secants[idx - 1] + secants[idx])

        # clamp tangents to prevent overshoot/wiggles
        for idx in range(n - 1):
            d_k = secants[idx]
            if abs(d_k) < 1e-9:
                slopes[idx] = 0.0
                slopes[idx + 1] = 0.0
            else:
                a = slopes[idx] / d_k
                b = slopes[idx + 1] / d_k
                norm_sq = a * a + b * b
                if norm_sq > 9.0:
                    tau = 3.0 / math.sqrt(norm_sq)
                    slopes[idx] = tau * a * d_k
                    slopes[idx + 1] = tau * b * d_k

        return slopes

    def _draw_smooth_polyline_arrow(
        self,
        axis,
        points,
        color,
        linestyle="-",
        linewidth=1.18,
        alpha=0.86,
    ):
        """draw a monotone-clamped cubic Bezier spline without wavy staircases."""
        if len(points) < 2:
            return

        if len(points) == 2:
            p0, p1 = points[0], points[1]
            if self._rankdir == "LR":
                dx = (p1[0] - p0[0]) * 0.42
                c1 = (p0[0] + dx, p0[1])
                c2 = (p1[0] - dx, p1[1])
            else:
                dy = (p1[1] - p0[1]) * 0.42
                c1 = (p0[0], p0[1] + dy)
                c2 = (p1[0], p1[1] - dy)
            verts = [p0, c1, c2, p1]
            codes = [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4]
        else:
            verts = [points[0]]
            codes = [Path.MOVETO]

            if self._rankdir == "LR":
                xs = [pt[0] for pt in points]
                ys = [pt[1] for pt in points]
                slopes = self._monotone_slopes(xs, ys)
                for idx in range(len(points) - 1):
                    dx = xs[idx + 1] - xs[idx]
                    c1 = (xs[idx] + dx / 3.0, ys[idx] + slopes[idx] * (dx / 3.0))
                    c2 = (xs[idx + 1] - dx / 3.0, ys[idx + 1] - slopes[idx + 1] * (dx / 3.0))
                    verts.extend([c1, c2, points[idx + 1]])
                    codes.extend([Path.CURVE4, Path.CURVE4, Path.CURVE4])
            else:
                ys = [pt[1] for pt in points]
                xs = [pt[0] for pt in points]
                slopes = self._monotone_slopes(ys, xs)
                for idx in range(len(points) - 1):
                    dy = ys[idx + 1] - ys[idx]
                    c1 = (xs[idx] + slopes[idx] * (dy / 3.0), ys[idx] + dy / 3.0)
                    c2 = (xs[idx + 1] - slopes[idx + 1] * (dy / 3.0), ys[idx + 1] - dy / 3.0)
                    verts.extend([c1, c2, points[idx + 1]])
                    codes.extend([Path.CURVE4, Path.CURVE4, Path.CURVE4])

        curve_path = Path(verts, codes)
        arrow_patch = patches.FancyArrowPatch(
            path=curve_path,
            arrowstyle="-|>,head_length=6.0,head_width=3.3",
            color=color,
            linestyle=linestyle,
            linewidth=linewidth,
            alpha=alpha,
            zorder=1,
        )
        axis.add_patch(arrow_patch)

    @staticmethod
    def _draw_cubic_arrow(axis, p0, p1, p2, p3, color, linestyle="--", linewidth=1.2):
        curve_path = Path(
            [p0, p1, p2, p3],
            [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4],
        )
        arrow_patch = patches.FancyArrowPatch(
            path=curve_path,
            arrowstyle="-|>,head_length=6.0,head_width=3.4",
            color=color,
            linestyle=linestyle,
            linewidth=linewidth,
            alpha=0.82,
            zorder=1,
        )
        axis.add_patch(arrow_patch)

    @staticmethod
    def _draw_places(
        axis,
        places,
        positions,
        place_labels,
        initial_marking,
        final_marking,
        label_fontsize=7.5,
    ):
        for place in places:
            if place not in positions:
                continue
            x_coord, y_coord = positions[place]
            init_tokens = initial_marking.get(place, 0)
            final_tokens = final_marking.get(place, 0)

            if init_tokens > 0:
                face_color = "#DCFCE7"
                edge_color = "#15803D"
                line_width = 2.4
            elif final_tokens > 0:
                face_color = "#FEE2E2"
                edge_color = "#B91C1C"
                line_width = 2.4
            else:
                face_color = "#FFFFFF"
                edge_color = "#334155"
                line_width = 1.6

            circle = patches.Circle(
                (x_coord, y_coord),
                radius=0.37,
                facecolor=face_color,
                edgecolor=edge_color,
                linewidth=line_width,
                zorder=4,
            )
            axis.add_patch(circle)

            if init_tokens > 0:
                token_label = "●" if init_tokens == 1 else str(init_tokens)
                axis.text(
                    x_coord,
                    y_coord,
                    token_label,
                    ha="center",
                    va="center",
                    fontsize=12.5,
                    fontweight="bold",
                    color="#15803D",
                    zorder=5,
                )
            elif final_tokens > 0:
                inner_circle = patches.Circle(
                    (x_coord, y_coord),
                    radius=0.24,
                    facecolor="none",
                    edgecolor="#B91C1C",
                    linewidth=1.4,
                    zorder=5,
                )
                axis.add_patch(inner_circle)
                axis.text(
                    x_coord,
                    y_coord,
                    "■",
                    ha="center",
                    va="center",
                    fontsize=8.2,
                    color="#B91C1C",
                    zorder=6,
                )

            label_text = place_labels.get(place, str(place.name))
            axis.text(
                x_coord,
                y_coord - 0.50,
                label_text,
                ha="center",
                va="top",
                fontsize=label_fontsize,
                fontweight="medium",
                color="#475569",
                bbox=dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none", alpha=0.88),
                zorder=5,
            )

    @staticmethod
    def _draw_transitions(axis, transitions, positions, node_sizes, label_fontsize=8.2):
        for transition in transitions:
            if transition not in positions:
                continue
            x_coord, y_coord = positions[transition]
            width, height, shape = node_sizes[transition]

            if shape == "tau":
                rect = patches.FancyBboxPatch(
                    (x_coord - width / 2, y_coord - height / 2),
                    width,
                    height,
                    boxstyle="round,pad=0.02,rounding_size=0.06",
                    facecolor="#1E293B",
                    edgecolor="#0F172A",
                    linewidth=1.3,
                    zorder=4,
                )
                axis.add_patch(rect)
            else:
                wrapped_label = textwrap.fill(str(transition.label), width=16)

                shadow = patches.FancyBboxPatch(
                    (x_coord - width / 2 + 0.04, y_coord - height / 2 - 0.04),
                    width,
                    height,
                    boxstyle="round,pad=0.04,rounding_size=0.12",
                    facecolor="#CBD5E1",
                    edgecolor="none",
                    alpha=0.55,
                    zorder=3,
                )
                axis.add_patch(shadow)

                rect = patches.FancyBboxPatch(
                    (x_coord - width / 2, y_coord - height / 2),
                    width,
                    height,
                    boxstyle="round,pad=0.04,rounding_size=0.12",
                    facecolor="#EFF6FF",
                    edgecolor="#1D4ED8",
                    linewidth=1.5,
                    zorder=4,
                )
                axis.add_patch(rect)
                axis.text(
                    x_coord,
                    y_coord,
                    wrapped_label,
                    ha="center",
                    va="center",
                    fontsize=label_fontsize,
                    fontweight="semibold",
                    color="#0F172A",
                    zorder=5,
                )

    @staticmethod
    def _add_legend(axis):
        legend_items = [
            patches.Patch(facecolor="#DCFCE7", edgecolor="#15803D", label="Initial Marking (im)"),
            patches.Patch(facecolor="#FEE2E2", edgecolor="#B91C1C", label="Final Marking (fm)"),
            patches.Patch(facecolor="#FFFFFF", edgecolor="#334155", label="Place"),
            patches.Patch(facecolor="#EFF6FF", edgecolor="#1D4ED8", label="Activity Transition"),
            patches.Patch(facecolor="#1E293B", edgecolor="#0F172A", label="Silent Transition (tau)"),
            patches.Patch(facecolor="#FEF3C7", edgecolor="#D97706", linestyle="--", label="Loop / Back-Edge"),
        ]
        axis.legend(
            handles=legend_items,
            loc="lower center",
            bbox_to_anchor=(0.5, -0.05),
            ncol=6,
            frameon=True,
            facecolor="white",
            edgecolor="#CBD5E1",
            fontsize=8.5,
        )


class PetriNetRendererFactory:
    """selects the best available Petri net renderer polymorphically."""

    # methods
    @staticmethod
    def create_renderer(preferred="auto", rankdir="LR"):
        graphviz_renderer = GraphvizPetriNetRenderer(rankdir=rankdir)
        matplotlib_renderer = MatplotlibPetriNetRenderer(rankdir=rankdir)

        if preferred == "graphviz":
            if graphviz_renderer.is_available():
                return graphviz_renderer
            return matplotlib_renderer

        if preferred == "matplotlib":
            return matplotlib_renderer

        if graphviz_renderer.is_available():
            return graphviz_renderer
        return matplotlib_renderer
