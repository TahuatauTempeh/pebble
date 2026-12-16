"""Headless CLI verification script using Pebble's backend modules.

Examples:
    python3 scripts/inspect_log.py path/to/log.xes.gz --stats
    python3 scripts/inspect_log.py path/to/log.xes.gz --filter-stack stack.json --stats
    python3 scripts/inspect_log.py path/to/log.xes.gz --discover inductive --noise 0.2 --evaluate
    python3 scripts/inspect_log.py path/to/log.xes.gz --map --act-pct 80 --path-pct 35 --render-map out.png
"""

import argparse
import os
import sys

os.environ["PM4PY_SHOW_PROGRESS_BAR"] = "False"

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.discovery.alpha_miner import AlphaProcessMiner  # noqa: E402
from core.discovery.heuristics_miner import HeuristicsProcessMiner  # noqa: E402
from core.discovery.inductive_miner import InductiveProcessMiner  # noqa: E402
from core.discovery.model_evaluator import PetriNetEvaluator  # noqa: E402
from core.exporter import PnmlModelExporter, RunSummaryJsonExporter  # noqa: E402
from core.filter_stack import FilterStack  # noqa: E402
from core.log_loader import EventLogLoader  # noqa: E402
from core.log_overview import LogOverviewCalculator  # noqa: E402
from core.process_map import ProcessMapBuilder, ProcessMapRendererFactory  # noqa: E402


def build_arg_parser():
    parser = argparse.ArgumentParser(
        description="Inspect XES / XES.GZ logs headlessly via Pebble's core engine."
    )
    parser.add_argument("log_path", help="Path to .xes or .xes.gz event log file")
    parser.add_argument(
        "--case-col",
        default="case:concept:name",
        help="Case ID column (default: case:concept:name)",
    )
    parser.add_argument(
        "--activity-col",
        default="concept:name",
        help="Activity column (default: concept:name)",
    )
    parser.add_argument(
        "--timestamp-col",
        default="time:timestamp",
        help="Timestamp column (default: time:timestamp)",
    )
    parser.add_argument(
        "--resource-col",
        default="org:resource",
        help="Resource column (default: org:resource)",
    )
    parser.add_argument(
        "--filter-stack",
        default=None,
        help="Optional path to a saved pebble.filter_stack .json file",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print global statistics, top activities, resources, and variants",
    )
    parser.add_argument(
        "--map",
        action="store_true",
        help="Compute Directly-Follows Process Map summary",
    )
    parser.add_argument(
        "--metric",
        default="frequency_abs",
        choices=[
            "frequency_abs",
            "frequency_case",
            "perf_mean",
            "perf_median",
            "perf_min",
            "perf_max",
            "perf_total",
        ],
        help="Process Map overlay metric (default: frequency_abs)",
    )
    parser.add_argument(
        "--act-pct",
        type=int,
        default=100,
        help="Process Map activities percentage 1..100 (default: 100)",
    )
    parser.add_argument(
        "--path-pct",
        type=int,
        default=35,
        help="Process Map paths percentage 1..100 (default: 35)",
    )
    parser.add_argument(
        "--render-map",
        default=None,
        help="Optional output path (.png or .svg) to render the Process Map",
    )
    parser.add_argument(
        "--discover",
        choices=["alpha", "heuristics", "inductive"],
        default=None,
        help="Run process discovery with the specified algorithm",
    )
    parser.add_argument(
        "--noise",
        type=float,
        default=0.2,
        help="Noise / dependency threshold for Inductive/Heuristics Miner (default: 0.2)",
    )
    parser.add_argument(
        "--evaluate",
        action="store_true",
        help="Evaluate soundness and 4 quality metrics after discovery",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=60,
        help="Per-metric evaluation timeout in seconds (default: 60)",
    )
    parser.add_argument(
        "--fast-eval",
        action="store_true",
        help="Enable Fast Eval (max 1,000 cases + skip precision on unsound models)",
    )
    parser.add_argument(
        "--export-pnml",
        default=None,
        help="Optional output path to export discovered Petri net as .pnml",
    )
    parser.add_argument(
        "--export-json",
        default=None,
        help="Optional output path to export reproducible Run Summary JSON",
    )
    return parser


def main(argv=None):
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    loader = EventLogLoader(
        case_column=args.case_col,
        activity_column=args.activity_col,
        timestamp_column=args.timestamp_col,
        resource_column=args.resource_col,
    )
    event_log = loader.load_from_file(args.log_path)
    filter_stack = None

    if args.filter_stack:
        filter_stack = FilterStack.load_from_file(args.filter_stack)
        event_log, summaries = filter_stack.apply_to_log(event_log)
        print(f"Applied filter stack ({len(summaries)} step(s)):")
        for step in summaries:
            print(
                f"  {step['step_index']}. {step['label']}: "
                f"{step['before_cases']:,} -> {step['after_cases']:,} cases"
            )

    overview_calc = LogOverviewCalculator()
    summary = overview_calc.build_summary(event_log)
    print(
        f"Active Log: {summary['file_name']} | Cases: {summary['total_cases']:,} | "
        f"Events: {summary['total_events']:,} | Activities: {summary['unique_activities']:,} | "
        f"Variants: {summary['unique_variants']:,} | Mean Cycle: {summary['mean_cycle_time_days']:.4f}d"
    )

    if args.stats:
        print("\nTop 10 Activities:")
        print(overview_calc.build_activity_frequency_table(event_log).head(10).to_string(index=False))
        if event_log.has_resource():
            print(f"\nTop 10 Resources ({event_log.get_resource_column()}):")
            print(overview_calc.build_resource_frequency_table(event_log).head(10).to_string(index=False))
        print("\nTop 5 Variants:")
        print(overview_calc.build_variants_table(event_log).head(5).to_string(index=False))

    if args.map or args.render_map:
        builder = ProcessMapBuilder()
        map_data = builder.build_map(
            event_log=event_log,
            metric_mode=args.metric,
            activity_pct=args.act_pct,
            path_pct=args.path_pct,
        )
        print(f"\nProcess Map: {map_data.build_summary_text()}")
        if args.render_map:
            renderer = ProcessMapRendererFactory.create_renderer(preferred="Auto", rankdir="LR")
            saved_map = renderer.render_to_file(map_data, args.render_map)
            print(f"Rendered Process Map to: {saved_map} ({renderer.get_renderer_name()})")

    discovery_result = None
    if args.discover:
        if args.discover == "alpha":
            miner = AlphaProcessMiner()
        elif args.discover == "heuristics":
            miner = HeuristicsProcessMiner(dependency_threshold=args.noise)
        else:
            miner = InductiveProcessMiner(noise_threshold=args.noise)

        discovery_result = miner.discover(event_log)
        print(
            f"\nDiscovery ({discovery_result.get_algorithm_name()}): "
            f"places={discovery_result.get_place_count()}, "
            f"visible={discovery_result.get_visible_transition_count()}, "
            f"silent={discovery_result.get_silent_transition_count()}, "
            f"arcs={discovery_result.get_arc_count()}, "
            f"time={discovery_result.get_discovery_seconds():.2f}s"
        )

        if args.evaluate:
            evaluator = PetriNetEvaluator()
            soundness = evaluator.check_soundness(
                discovery_result,
                timeout_seconds=args.timeout,
            )
            metrics = evaluator.evaluate_quality(
                event_log=event_log,
                discovery_result=discovery_result,
                timeout_seconds=args.timeout,
                skip_precision_if_unsound=args.fast_eval,
                eval_max_cases=1000 if args.fast_eval else None,
            )
            print(f"Soundness: {soundness.get_status_label()}")
            print(
                f"Metrics: fitness={metrics.format_metric('fitness')}, "
                f"precision={metrics.format_metric('precision')}, "
                f"generalization={metrics.format_metric('generalization')}, "
                f"simplicity={metrics.format_metric('simplicity')}"
            )

        if args.export_pnml:
            saved_pnml = PnmlModelExporter().export(discovery_result, args.export_pnml)
            print(f"Exported PNML: {saved_pnml}")

        if args.export_json:
            saved_json = RunSummaryJsonExporter().export(
                {
                    "discovery_result": discovery_result,
                    "filter_stack": filter_stack,
                    "environment": overview_calc.get_environment_info(),
                },
                args.export_json,
            )
            print(f"Exported Run Summary JSON: {saved_json}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
