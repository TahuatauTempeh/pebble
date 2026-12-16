# top-level pickleable worker functions for multiprocessing process discovery & evaluation
# runs pm4py computations in an isolated child process so the tkinter gui never freezes

import gc
import os
import tempfile
import time

from core.discovery.alpha_miner import AlphaProcessMiner
from core.discovery.heuristics_miner import HeuristicsProcessMiner
from core.discovery.inductive_miner import InductiveProcessMiner
from core.discovery.model_evaluator import PetriNetEvaluator
from core.discovery.petri_net_renderer import PetriNetRendererFactory
from models.discovery_result import DiscoveryResult


def _build_miner(algo_name, param_value):
    if algo_name == "Alpha Miner":
        return AlphaProcessMiner()
    if algo_name == "Heuristics Miner":
        return HeuristicsProcessMiner(dependency_threshold=float(param_value))
    if algo_name == "Inductive Miner":
        return InductiveProcessMiner(noise_threshold=float(param_value))
    raise ValueError(f"Unknown process discovery algorithm: {algo_name}")


def _discover_from_slim_df(
    miner,
    slim_df,
    case_col,
    activity_col,
    timestamp_col,
    dataset_label,
):
    import pm4py
    from pm4py.util import constants as pm4py_constants

    pm4py_constants.SHOW_PROGRESS_BAR = False
    start_clock = time.perf_counter()
    petri_net, initial_marking, final_marking = miner._run_discovery(
        dataframe=slim_df,
        case_column=case_col,
        activity_column=activity_col,
        timestamp_column=timestamp_col,
    )
    discovery_seconds = time.perf_counter() - start_clock

    return DiscoveryResult(
        algorithm_name=miner.get_name(),
        parameters=miner.get_parameters(),
        petri_net=petri_net,
        initial_marking=initial_marking,
        final_marking=final_marking,
        evaluated_cases=int(slim_df[case_col].nunique()),
        evaluated_events=int(len(slim_df)),
        discovery_seconds=discovery_seconds,
        pm4py_version=getattr(pm4py, "__version__", "unknown"),
        dataset_label=dataset_label,
    )


def _render_preview_png(discovery_result, renderer_pref, rankdir, dpi=120):
    renderer = PetriNetRendererFactory.create_renderer(renderer_pref, rankdir=rankdir)
    file_descriptor, temp_png = tempfile.mkstemp(suffix=".png")
    os.close(file_descriptor)
    renderer.render_to_file(discovery_result, temp_png, dpi=dpi)
    return temp_png, renderer.get_renderer_name()


def run_discovery_job(
    status_callback,
    slim_df,
    case_col,
    activity_col,
    timestamp_col,
    dataset_label,
    algo_name,
    param_value,
    renderer_pref,
    rankdir,
):
    """discover a petri net in a child process and render a lightweight preview png."""
    miner = _build_miner(algo_name, param_value)
    status_callback(f"Discovering Petri net with {miner.get_name()}...")
    discovery_result = _discover_from_slim_df(
        miner=miner,
        slim_df=slim_df,
        case_col=case_col,
        activity_col=activity_col,
        timestamp_col=timestamp_col,
        dataset_label=dataset_label,
    )

    status_callback("Rendering Petri net preview...")
    temp_png, renderer_name = _render_preview_png(
        discovery_result=discovery_result,
        renderer_pref=renderer_pref,
        rankdir=rankdir,
        dpi=120,
    )
    return discovery_result, temp_png, renderer_name


def run_evaluation_job(
    status_callback,
    slim_df,
    case_col,
    activity_col,
    timestamp_col,
    discovery_result,
    timeout_seconds=45,
    skip_precision_if_unsound=False,
    eval_max_cases=None,
):
    """evaluate soundness and all 4 quality dimensions in a child process."""
    evaluator = PetriNetEvaluator()
    if eval_max_cases is None and skip_precision_if_unsound:
        eval_max_cases = 1000

    soundness = evaluator.check_soundness(
        discovery_result,
        status_callback=status_callback,
        timeout_seconds=timeout_seconds,
    )
    metrics = evaluator.evaluate_quality_on_slim_df(
        slim_df=slim_df,
        case_column=case_col,
        activity_column=activity_col,
        timestamp_column=timestamp_col,
        discovery_result=discovery_result,
        status_callback=status_callback,
        timeout_seconds=timeout_seconds,
        skip_precision_if_unsound=skip_precision_if_unsound,
        eval_max_cases=eval_max_cases,
    )
    return soundness, metrics


def run_compare_all_job(
    status_callback,
    slim_df,
    case_col,
    activity_col,
    timestamp_col,
    dataset_label,
    dep_threshold,
    noise_threshold,
    renderer_pref,
    rankdir,
    timeout_seconds=45,
    skip_precision_if_unsound=False,
    eval_max_cases=None,
):
    """discover and evaluate Alpha, Heuristics, and Inductive miners in a child process."""
    evaluator = PetriNetEvaluator()
    miners = [
        AlphaProcessMiner(),
        HeuristicsProcessMiner(dependency_threshold=float(dep_threshold)),
        InductiveProcessMiner(noise_threshold=float(noise_threshold)),
    ]

    if eval_max_cases is None and skip_precision_if_unsound:
        eval_max_cases = 1000

    eval_sample_note = None
    target_eval_df = slim_df
    if eval_max_cases is not None and int(eval_max_cases) > 0:
        target_eval_df, sampled_cnt, total_cnt = evaluator.sample_slim_df_for_eval(
            slim_df, case_col, max_cases=int(eval_max_cases)
        )
        if sampled_cnt < total_cnt:
            eval_sample_note = (
                f"Fast Eval evaluated fitness/precision/generalization on "
                f"{sampled_cnt:,} evenly spaced cases (out of {total_cnt:,})."
            )
            status_callback(
                f"Preparing compact EventLog (Fast Eval sample: {sampled_cnt:,} / {total_cnt:,} cases)..."
            )
        else:
            status_callback("Preparing compact EventLog once for all 3 miners...")
    else:
        status_callback("Preparing compact EventLog once for all 3 miners...")

    pm4py_event_log = evaluator.prepare_pm4py_event_log(
        slim_df=target_eval_df,
        case_column=case_col,
        activity_column=activity_col,
        timestamp_column=timestamp_col,
    )

    comparison_entries = []
    for index, miner in enumerate(miners, start=1):
        status_callback(f"[{index}/{len(miners)}] Discovering {miner.get_name()}...")
        discovery_result = _discover_from_slim_df(
            miner=miner,
            slim_df=slim_df,
            case_col=case_col,
            activity_col=activity_col,
            timestamp_col=timestamp_col,
            dataset_label=dataset_label,
        )

        def forward_metric_status(msg, prefix=f"[{index}/{len(miners)}] {miner.get_name()}"):
            status_callback(f"{prefix}: {msg}")

        soundness = evaluator.check_soundness(
            discovery_result,
            status_callback=forward_metric_status,
            timeout_seconds=timeout_seconds,
        )

        metrics = evaluator.evaluate_quality_on_slim_df(
            slim_df=target_eval_df,
            case_column=case_col,
            activity_column=activity_col,
            timestamp_column=timestamp_col,
            discovery_result=discovery_result,
            status_callback=forward_metric_status,
            pm4py_event_log=pm4py_event_log,
            timeout_seconds=timeout_seconds,
            skip_precision_if_unsound=skip_precision_if_unsound,
        )
        if eval_sample_note:
            details = metrics.get_fitness_details()
            details["eval_sample_note"] = eval_sample_note
            metrics._fitness_details = details
        comparison_entries.append((discovery_result, soundness, metrics))
        gc.collect()

    # render only the first model upfront; render others lazily on row click
    status_callback("Rendering first model preview...")
    first_png, renderer_name = _render_preview_png(
        discovery_result=comparison_entries[0][0],
        renderer_pref=renderer_pref,
        rankdir=rankdir,
        dpi=120,
    )
    return comparison_entries, first_png, renderer_name


def run_render_job(
    status_callback,
    discovery_result,
    renderer_pref,
    rankdir,
    dpi=120,
):
    """render a discovered petri net to a temp png inside a child process."""
    status_callback(f"Rendering Petri net ({rankdir})...")
    return _render_preview_png(
        discovery_result=discovery_result,
        renderer_pref=renderer_pref,
        rankdir=rankdir,
        dpi=dpi,
    )
