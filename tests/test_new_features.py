# automated tests for Pebble's Process Map, FilterStack, Resource/Attribute stats,
# column remapping, PNML/JSON exports, and headless CLI inspection script

import json
import os

import pandas as pd
import pytest

from core.discovery.inductive_miner import InductiveProcessMiner
from core.discovery.model_evaluator import PetriNetEvaluator
from core.exporter import PnmlModelExporter, RunSummaryJsonExporter
from core.filter_stack import FilterStack, FilterStep
from core.log_loader import EventLogLoader
from core.log_overview import LogOverviewCalculator
from core.process_map import (
    MatplotlibProcessMapRenderer,
    ProcessMapBuilder,
    ProcessMapRendererFactory,
)
from scripts.inspect_log import main as cli_main
from tests.synthetic_log_builder import SyntheticLogBuilder


def _build_sample_log():
    builder = SyntheticLogBuilder()
    # C1: A -> B -> D (Alice, Alice, Bob)
    builder.add_event("C1", "Register", "2026-01-01T08:00:00Z", resource="Alice")
    builder.add_event("C1", "Approve", "2026-01-01T10:00:00Z", resource="Alice")
    builder.add_event("C1", "Close", "2026-01-01T14:00:00Z", resource="Bob")
    # C2: A -> C -> D (Bob, missing resource, Alice)
    builder.add_event("C2", "Register", "2026-01-02T09:00:00Z", resource="Bob")
    builder.add_event("C2", "Review", "2026-01-02T12:00:00Z", resource=None)
    builder.add_event("C2", "Close", "2026-01-02T18:00:00Z", resource="Alice")
    # C3: A -> D (Bob, Bob)
    builder.add_event("C3", "Register", "2026-01-03T08:00:00Z", resource="Bob")
    builder.add_event("C3", "Close", "2026-01-03T09:00:00Z", resource="Bob")
    return builder.build_event_log(file_name="sample_ops.xes")


def test_resource_and_attribute_value_distributions():
    log_data = _build_sample_log()
    calc = LogOverviewCalculator()

    res_df = calc.build_resource_frequency_table(log_data)
    assert list(res_df.columns) == [
        "resource",
        "event_count",
        "case_count",
        "event_share_pct",
        "case_coverage_pct",
    ]
    row_map = dict(zip(res_df["resource"], res_df["event_count"]))
    assert row_map["Bob"] == 4
    assert row_map["Alice"] == 3
    assert row_map["(missing)"] == 1

    dist_df, total_unique = calc.build_attribute_value_distribution(
        log_data,
        "concept:name",
        max_values=2,
    )
    assert total_unique == 4
    assert len(dist_df) == 2
    assert set(dist_df["value"]) == {"Register", "Close"}


def test_remap_log_changes_resource_column_cleanly():
    df = pd.DataFrame([
        {
            "case:concept:name": "X1",
            "concept:name": "Start",
            "time:timestamp": "2026-01-01T08:00:00Z",
            "org:group": "TeamA",
        },
        {
            "case:concept:name": "X1",
            "concept:name": "Finish",
            "time:timestamp": "2026-01-01T09:00:00Z",
            "org:group": "TeamB",
        },
    ])
    loader = EventLogLoader()
    log_data = loader.prepare_dataframe(df, file_path="no_resource.xes")
    assert log_data.has_resource() is False

    remapped = loader.remap_log(
        event_log=log_data,
        case_column="case:concept:name",
        activity_column="concept:name",
        timestamp_column="time:timestamp",
        resource_column="org:group",
    )
    assert remapped.has_resource() is True
    assert remapped.get_resource_column() == "org:group"

    res_df = LogOverviewCalculator().build_resource_frequency_table(remapped)
    assert set(res_df["resource"]) == {"TeamA", "TeamB"}

    with pytest.raises(ValueError):
        loader.remap_log(
            event_log=log_data,
            case_column="missing_col",
            activity_column="concept:name",
            timestamp_column="time:timestamp",
        )


def test_filter_stack_composition_and_json_roundtrip(tmp_path):
    log_data = _build_sample_log()
    step1 = FilterStep(
        rule_type="endpoint",
        params={"activity_a": "Register", "position": "first"},
        label="Starts with Register",
    )
    step2 = FilterStep(
        rule_type="contains",
        params={"activity_a": "Approve"},
        label="Contains Approve",
    )

    stack = FilterStack([step1, step2])
    assert stack.move_down(0) == 1
    assert [s.get_label() for s in stack.get_steps()] == ["Contains Approve", "Starts with Register"]
    assert stack.move_up(1) == 0

    json_path = tmp_path / "pipeline.json"
    stack.save_to_file(str(json_path))
    reloaded = FilterStack.load_from_file(str(json_path))
    assert reloaded.get_step_count() == 2

    filtered_log, summaries = reloaded.apply_to_log(log_data)
    assert len(summaries) == 2
    assert filtered_log.get_total_cases() == 1
    assert filtered_log.get_case_durations_ref()["case_id"].tolist() == ["C1"]


def test_process_map_builder_and_renderers(tmp_path):
    log_data = _build_sample_log()
    builder = ProcessMapBuilder()

    # full map
    full_map = builder.build_map(log_data, metric_mode="frequency_abs", activity_pct=100, path_pct=100)
    assert len(full_map.get_activities()) == 4
    assert ("Register", "Approve") in full_map.get_edges()
    assert ("Register", "Close") in full_map.get_edges()
    assert full_map.get_hidden_case_count() == 0

    # project to top 50% activities -> Register (3) and Close (3) remain, paths merge through Approve/Review
    proj_map = builder.build_map(log_data, metric_mode="perf_mean", activity_pct=50, path_pct=100)
    assert set(proj_map.get_activities().keys()) == {"Register", "Close"}
    merged_edge = proj_map.get_edges()[("Register", "Close")]
    assert merged_edge["event_count"] == 3
    assert merged_edge["case_count"] == 3
    assert merged_edge["mean_sec"] > 0.0

    # render with matplotlib fallback directly (always available)
    png_path = tmp_path / "map_lr.png"
    svg_path = tmp_path / "map_tb.svg"
    lr_renderer = MatplotlibProcessMapRenderer(rankdir="LR")
    svg_fast = lr_renderer.render_to_svg_string(full_map)
    assert "<svg" in svg_fast and "<path" in svg_fast and "<text" in svg_fast
    lr_renderer.render_to_file(full_map, str(png_path))
    MatplotlibProcessMapRenderer(rankdir="TB").render_to_file(proj_map, str(svg_path))
    assert png_path.exists() and png_path.stat().st_size > 1000
    assert svg_path.exists() and "<svg" in svg_path.read_text(encoding="utf-8").lower()

    # factory Auto render works on any machine
    auto_out = tmp_path / "map_auto.png"
    ProcessMapRendererFactory.create_renderer("Auto", rankdir="LR").render_to_file(
        full_map, str(auto_out)
    )
    assert auto_out.exists() and auto_out.stat().st_size > 1000


def test_pnml_and_run_summary_json_exporters(tmp_path):
    log_data = _build_sample_log()
    discovery_res = InductiveProcessMiner(noise_threshold=0.0).discover(log_data)
    evaluator = PetriNetEvaluator()
    evaluator.check_soundness(discovery_res, timeout_seconds=30)
    evaluator.evaluate_quality(log_data, discovery_res, timeout_seconds=30)

    pnml_path = tmp_path / "model.pnml"
    saved_pnml = PnmlModelExporter().export(discovery_res, str(pnml_path))
    assert os.path.exists(saved_pnml)
    assert "<pnml" in pnml_path.read_text(encoding="utf-8").lower()

    stack = FilterStack([FilterStep(rule_type="contains", params={"activity_a": "Register"})])
    json_path = tmp_path / "run_summary.json"
    saved_json = RunSummaryJsonExporter().export(
        {
            "discovery_result": discovery_res,
            "filter_stack": stack,
            "environment": LogOverviewCalculator().get_environment_info(),
        },
        str(json_path),
    )
    payload = json.loads(open(saved_json, "r", encoding="utf-8").read())
    assert payload["schema"] == "pebble.run_summary"
    assert payload["discovery"]["algorithm"] == "Inductive Miner"
    assert payload["filter_stack"]["steps"][0]["rule_type"] == "contains"


def test_cli_inspect_log_script_end_to_end(tmp_path, capsys):
    xes_path = tmp_path / "cli_sample.xes"
    SyntheticLogBuilder().add_event("C1", "A", "2026-01-01T08:00:00Z", resource="R1").add_event(
        "C1", "B", "2026-01-01T09:00:00Z", resource="R2"
    ).add_event(
        "C2", "A", "2026-01-02T08:00:00Z", resource="R1"
    ).add_event(
        "C2", "B", "2026-01-02T10:00:00Z", resource="R2"
    ).write_xes(str(xes_path))

    stack_path = tmp_path / "stack.json"
    FilterStack([FilterStep("contains", {"activity_a": "A"})]).save_to_file(str(stack_path))

    map_png = tmp_path / "cli_map.png"
    out_pnml = tmp_path / "cli_model.pnml"
    out_json = tmp_path / "cli_summary.json"

    exit_code = cli_main([
        str(xes_path),
        "--filter-stack", str(stack_path),
        "--stats",
        "--map",
        "--render-map", str(map_png),
        "--discover", "inductive",
        "--noise", "0.0",
        "--evaluate",
        "--export-pnml", str(out_pnml),
        "--export-json", str(out_json),
    ])
    captured = capsys.readouterr().out
    assert exit_code == 0
    assert "Top 10 Activities:" in captured
    assert "Process Map:" in captured
    assert "Soundness: Sound" in captured
    assert map_png.exists() and out_pnml.exists() and out_json.exists()
