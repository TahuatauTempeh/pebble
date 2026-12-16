# unit tests for Stage 2 + Comparison: Alpha Miner, Heuristics Miner, Inductive Miner,
# Soundness, 4 quality metrics, PNG/SVG Petri net rendering, and multi-model CSV export

import os

import pandas as pd
import pytest

from core.discovery import (
    AlphaProcessMiner,
    HeuristicsProcessMiner,
    InductiveProcessMiner,
    MatplotlibPetriNetRenderer,
    PetriNetEvaluator,
)
from core.discovery.model_evaluator import _metric_timeout
from core.discovery.discovery_worker import (
    run_compare_all_job,
    run_discovery_job,
    run_evaluation_job,
)
from core.exporter import DiscoveryMetricsCsvExporter
from tests.synthetic_log_builder import SyntheticLogBuilder


def _build_sepsis_like_log():
    builder = SyntheticLogBuilder()
    traces = [
        ("P1", ["ER Registration", "ER Triage", "Leucocytes", "Admission NC", "Release A"]),
        ("P2", ["ER Registration", "ER Triage", "CRP", "Admission NC", "Release A"]),
        ("P3", ["ER Registration", "ER Triage", "Leucocytes", "CRP", "Release B"]),
        ("P4", ["ER Registration", "ER Triage", "Leucocytes", "Admission NC", "Release A"]),
    ]
    for case_index, (case_id, activities) in enumerate(traces):
        for step_index, activity in enumerate(activities):
            timestamp = f"2026-03-0{case_index + 1} {8 + step_index:02d}:00:00+00:00"
            builder.add_event(case_id, activity, timestamp, lifecycle="complete", resource="Nurse_A")
    return builder.build_event_log(file_name="sepsis_synthetic.xes")


@pytest.mark.parametrize(
    "miner",
    [
        AlphaProcessMiner(),
        HeuristicsProcessMiner(dependency_threshold=0.5),
        InductiveProcessMiner(noise_threshold=0.0),
    ],
)
def test_discovery_soundness_metrics_and_rendering(miner, tmp_path):
    event_log = _build_sepsis_like_log()
    evaluator = PetriNetEvaluator()

    discovery_result = miner.discover(event_log)
    assert discovery_result.get_evaluated_cases() == 4
    assert discovery_result.get_evaluated_events() == 20
    assert discovery_result.get_place_count() > 0
    assert discovery_result.get_transition_count() > 0
    assert discovery_result.get_discovery_seconds() >= 0.0

    soundness = evaluator.check_soundness(discovery_result)
    assert soundness.get_status_label() in ("Sound", "Not Sound", "N/A")
    # verify tuple was properly unpacked into bool (never raw tuple)
    assert soundness.get_is_sound() in (True, False, None)

    metrics = evaluator.evaluate_quality(event_log, discovery_result)
    assert metrics.get_fitness() is not None
    assert 0.0 <= metrics.get_fitness() <= 1.0
    assert metrics.get_precision() is not None
    assert 0.0 <= metrics.get_precision() <= 1.0
    assert metrics.get_generalization() is not None
    assert 0.0 <= metrics.get_generalization() <= 1.0
    assert metrics.get_simplicity() is not None
    assert 0.0 <= metrics.get_simplicity() <= 1.0

    # verify PNG and SVG export using built-in Matplotlib renderer
    renderer = MatplotlibPetriNetRenderer()
    png_path = str(tmp_path / f"{miner.get_name().replace(' ', '_')}.png")
    svg_path = str(tmp_path / f"{miner.get_name().replace(' ', '_')}.svg")
    renderer.render_to_file(discovery_result, png_path)
    renderer.render_to_file(discovery_result, svg_path)

    assert os.path.exists(png_path) and os.path.getsize(png_path) > 1000
    assert os.path.exists(svg_path) and os.path.getsize(svg_path) > 1000

    # verify single-model metrics CSV export
    csv_path = str(tmp_path / "metrics.csv")
    DiscoveryMetricsCsvExporter().export(discovery_result, csv_path)
    assert os.path.exists(csv_path) and os.path.getsize(csv_path) > 50


def test_multi_model_comparison_csv_export(tmp_path):
    event_log = _build_sepsis_like_log()
    evaluator = PetriNetEvaluator()
    results = []
    for miner in (
        AlphaProcessMiner(),
        HeuristicsProcessMiner(dependency_threshold=0.5),
        InductiveProcessMiner(noise_threshold=0.0),
    ):
        res = miner.discover(event_log)
        evaluator.check_soundness(res)
        evaluator.evaluate_quality(event_log, res)
        results.append(res)

    comparison_csv = str(tmp_path / "comparison.csv")
    DiscoveryMetricsCsvExporter().export(results, comparison_csv)
    df = pd.read_csv(comparison_csv)
    assert len(df) == 3
    assert df["Algorithm"].tolist() == [
        "Alpha Miner",
        "Heuristics Miner",
        "Inductive Miner",
    ]


def test_case_subset_creation():
    event_log = _build_sepsis_like_log()
    subset = event_log.create_case_subset(2)
    assert subset.get_total_cases() == 2
    assert "subset: 2 cases" in subset.get_file_name()


def test_metric_timeout_records_na_on_slow_call(monkeypatch):
    import signal
    import time
    import pm4py

    has_sigalrm = hasattr(signal, "SIGALRM")
    if has_sigalrm:
        with pytest.raises(TimeoutError, match="Timed out after 1s"):
            with _metric_timeout(1):
                time.sleep(2)

    event_log = _build_sepsis_like_log()
    disc_res = InductiveProcessMiner(noise_threshold=0.0).discover(event_log)

    def slow_precision(*_args, **_kwargs):
        if not has_sigalrm:
            raise TimeoutError("Timed out after 1s")
        time.sleep(2)
        return 0.5

    monkeypatch.setattr(pm4py, "precision_token_based_replay", slow_precision)
    metrics = PetriNetEvaluator().evaluate_quality(
        event_log,
        disc_res,
        timeout_seconds=1,
    )
    assert metrics.get_fitness() is not None
    assert metrics.get_precision() is None
    assert "Timed out after 1s" in metrics.format_metric("precision")
    assert metrics.get_generalization() is not None
    assert metrics.get_simplicity() is not None


def test_slim_dataframe_and_discovery_worker_jobs():
    event_log = _build_sepsis_like_log()
    slim_df = event_log.get_slim_dataframe()
    assert list(slim_df.columns) == [
        event_log.get_case_column(),
        event_log.get_activity_column(),
        event_log.get_timestamp_column(),
    ]

    messages = []
    disc_res, png_path, renderer_name = run_discovery_job(
        status_callback=messages.append,
        slim_df=slim_df,
        case_col=event_log.get_case_column(),
        activity_col=event_log.get_activity_column(),
        timestamp_col=event_log.get_timestamp_column(),
        dataset_label=event_log.get_file_name(),
        algo_name="Inductive Miner",
        param_value=0.0,
        renderer_pref="matplotlib",
        rankdir="LR",
    )
    assert os.path.exists(png_path) and os.path.getsize(png_path) > 1000
    assert "Built-in" in renderer_name
    os.remove(png_path)

    soundness, metrics = run_evaluation_job(
        status_callback=messages.append,
        slim_df=slim_df,
        case_col=event_log.get_case_column(),
        activity_col=event_log.get_activity_column(),
        timestamp_col=event_log.get_timestamp_column(),
        discovery_result=disc_res,
    )
    assert soundness.get_status_label() == "Sound"
    assert metrics.get_fitness() == pytest.approx(1.0, rel=1e-4)

    entries, first_png, _r_name = run_compare_all_job(
        status_callback=messages.append,
        slim_df=slim_df,
        case_col=event_log.get_case_column(),
        activity_col=event_log.get_activity_column(),
        timestamp_col=event_log.get_timestamp_column(),
        dataset_label=event_log.get_file_name(),
        dep_threshold=0.5,
        noise_threshold=0.0,
        renderer_pref="matplotlib",
        rankdir="LR",
    )
    assert len(entries) == 3
    assert os.path.exists(first_png)
    os.remove(first_png)


def test_single_pass_tbr_matches_pm4py_defaults():
    import pm4py

    event_log = _build_sepsis_like_log()
    disc_res = InductiveProcessMiner(noise_threshold=0.0).discover(event_log)
    slim_df = event_log.get_slim_dataframe()
    pm4py_log = pm4py.convert_to_event_log(slim_df, case_id_key=event_log.get_case_column())

    net = disc_res.get_petri_net()
    im = disc_res.get_initial_marking()
    fm = disc_res.get_final_marking()

    ref_fit = pm4py.fitness_token_based_replay(
        pm4py_log,
        net,
        im,
        fm,
        activity_key=event_log.get_activity_column(),
        timestamp_key=event_log.get_timestamp_column(),
        case_id_key=event_log.get_case_column(),
    )["log_fitness"]
    ref_gen = pm4py.generalization_tbr(
        pm4py_log,
        net,
        im,
        fm,
        activity_key=event_log.get_activity_column(),
        timestamp_key=event_log.get_timestamp_column(),
        case_id_key=event_log.get_case_column(),
    )

    metrics = PetriNetEvaluator().evaluate_quality(event_log, disc_res)
    assert metrics.get_fitness() == pytest.approx(float(ref_fit), abs=1e-6)
    assert metrics.get_generalization() == pytest.approx(float(ref_gen), abs=1e-6)


def test_fast_eval_skips_precision_on_unsound_net():
    from models.discovery_result import SoundnessResult

    event_log = _build_sepsis_like_log()
    disc_res = AlphaProcessMiner().discover(event_log)
    disc_res.set_soundness_result(SoundnessResult(status_label="Not Sound", is_sound=False))

    metrics = PetriNetEvaluator().evaluate_quality(
        event_log,
        disc_res,
        skip_precision_if_unsound=True,
    )
    assert metrics.get_fitness() is not None
    assert metrics.get_precision() is None
    assert "Fast Eval" in metrics.format_metric("precision")
    assert metrics.get_generalization() is not None
    assert metrics.get_simplicity() is not None


def test_fast_eval_sampling_and_compare_job_sample():
    event_log = _build_sepsis_like_log()
    slim_df = event_log.get_slim_dataframe()
    sampled_df, sampled_count, total_count = PetriNetEvaluator.sample_slim_df_for_eval(
        slim_df,
        event_log.get_case_column(),
        max_cases=2,
    )
    assert total_count == 4
    assert sampled_count == 2
    assert sampled_df[event_log.get_case_column()].nunique() == 2

    # verify compare job runs cleanly with Fast Eval sampling enabled
    messages = []
    entries, first_png, _r_name = run_compare_all_job(
        status_callback=messages.append,
        slim_df=slim_df,
        case_col=event_log.get_case_column(),
        activity_col=event_log.get_activity_column(),
        timestamp_col=event_log.get_timestamp_column(),
        dataset_label=event_log.get_file_name(),
        dep_threshold=0.5,
        noise_threshold=0.2,
        renderer_pref="matplotlib",
        rankdir="LR",
        skip_precision_if_unsound=True,
        eval_max_cases=2,
    )
    assert len(entries) == 3
    # discovery still ran on all 4 cases even though evaluation sampled 2 cases
    assert all(res.get_evaluated_cases() == 4 for res, _s, _m in entries)
    assert any("eval_sample_note" in m.get_fitness_details() for _res, _s, m in entries)
    assert os.path.exists(first_png)
    os.remove(first_png)
