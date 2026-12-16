# local HTTP/JSON bridge server wrapping Pebble's core/ and models/ for Tauri
# binds to 127.0.0.1:<ephemeral-port> with a per-launch X-Pebble-Token secret

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import multiprocessing
import os
import secrets
import sys
import tempfile
import threading
from urllib.parse import parse_qs, unquote, urlparse
import urllib.request

os.environ["PM4PY_SHOW_PROGRESS_BAR"] = "False"

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from core.analyzers.preset_factory import AnalysisPresetFactory  # noqa: E402
from core.case_explorer import CaseExplorerService  # noqa: E402
from core.discovery.discovery_worker import (  # noqa: E402
    _build_miner,
    _discover_from_slim_df,
)
from core.discovery.model_evaluator import PetriNetEvaluator  # noqa: E402
from core.discovery.petri_net_renderer import PetriNetRendererFactory  # noqa: E402
from core.exporter import (  # noqa: E402
    CaseListCsvExporter,
    DiscoveryMetricsCsvExporter,
    PnmlModelExporter,
    RunSummaryJsonExporter,
    SummaryCsvExporter,
    XesSublogExporter,
)
from core.filter_stack import FilterStack, FilterStep  # noqa: E402
from core.log_loader import EventLogLoader  # noqa: E402
from core.log_overview import LogOverviewCalculator  # noqa: E402
from core.process_map import ProcessMapBuilder, ProcessMapRendererFactory  # noqa: E402


def sanitize_json(value):
    """recursively convert numpy/pandas scalars and NaNs into valid JSON values."""
    if value is None or isinstance(value, (bool, str, int)):
        return value
    if isinstance(value, float):
        return None if (math.isnan(value) or math.isinf(value)) else value
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        as_float = float(value)
        return None if (math.isnan(as_float) or math.isinf(as_float)) else as_float
    if isinstance(value, (pd.Timestamp,)):
        return str(value)
    if isinstance(value, dict):
        return {str(k): sanitize_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_json(item) for item in value]
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    return str(value)


def _parse_semver(version_str):
    """parse 'v1.2.3-beta' into a comparable (1, 2, 3) tuple."""
    cleaned = str(version_str or "").strip().lstrip("vV")
    cleaned = cleaned.split("-", 1)[0].split("+", 1)[0]
    parts = []
    for seg in cleaned.split("."):
        digits = "".join(ch for ch in seg if ch.isdigit())
        if digits:
            parts.append(int(digits))
        else:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def _pick_os_download_url(assets, fallback_url):
    """choose the best direct release asset URL for the current OS."""
    if not isinstance(assets, list):
        return fallback_url

    candidates = []
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        if name and url:
            candidates.append((name.lower(), url))

    if sys.platform == "darwin":
        for ext in (".zip", ".dmg"):
            for lname, url in candidates:
                if "macos" in lname and lname.endswith(ext):
                    return url
    elif sys.platform.startswith("win"):
        for ext in (".zip", ".exe", ".msi"):
            for lname, url in candidates:
                if "windows" in lname and lname.endswith(ext):
                    return url
    else:
        for lname, url in candidates:
            if "linux" in lname and lname.endswith(".tar.gz"):
                return url
        for lname, url in candidates:
            if lname.endswith(".appimage"):
                return url

    return fallback_url


def dataframe_to_records(df, columns=None, limit=None):
    """convert a DataFrame slice into JSON-safe list of dicts."""
    if df is None or df.empty:
        return []
    sub = df if limit is None else df.iloc[:limit]
    if columns:
        cols = [col for col in columns if col in sub.columns]
        sub = sub[cols]
    return sanitize_json(sub.to_dict(orient="records"))


class PebbleService:
    """encapsulates all process mining session state and operations for the API."""

    # constructor
    def __init__(self):
        self._lock = threading.RLock()
        self._cancel_event = threading.Event()
        self._loader = EventLogLoader()
        self._overview_calc = LogOverviewCalculator()
        self._explorer = CaseExplorerService()
        self._map_builder = ProcessMapBuilder()
        self._evaluator = PetriNetEvaluator()

        self._original_log = None
        self._active_log = None
        self._filter_stack = FilterStack()
        self._latest_analysis = None
        self._latest_analyzer = None
        self._latest_filter_step = None
        self._suite_results = []
        self._latest_map_data = None
        self._discovery_results = {}
        self._current_algo = None

    # methods
    def request_cancel(self):
        """signal any running multi-step backend job to stop cleanly."""
        self._cancel_event.set()
        return {"cancelled": True}

    def get_about_info(self):
        current_version = os.environ.get("PEBBLE_APP_VERSION", "0.1.1").strip() or "0.1.1"
        return {
            "app_version": current_version,
            "environment": self._overview_calc.get_environment_info(),
            "state": self.get_state(),
        }

    def check_for_updates(self):
        """check GitHub latest release without failing on offline environments."""
        current_version = os.environ.get("PEBBLE_APP_VERSION", "0.1.1").strip() or "0.1.1"
        fallback_release_url = "https://github.com/TahuatauTempeh/pebble/releases"
        api_url = "https://api.github.com/repos/TahuatauTempeh/pebble/releases/latest"
        req = urllib.request.Request(
            api_url,
            headers={
                "User-Agent": "Pebble-App",
                "Accept": "application/vnd.github+json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=4) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            latest_tag = str(payload.get("tag_name") or "").strip()
            latest_version = latest_tag.lstrip("vV")
            html_url = str(payload.get("html_url") or fallback_release_url)
            download_url = _pick_os_download_url(payload.get("assets") or [], html_url)
            body = str(payload.get("body") or "").strip()
            if len(body) > 2000:
                body = body[:2000] + "\n..."
            update_available = bool(latest_version) and (
                _parse_semver(latest_tag) > _parse_semver(current_version)
            )
            return {
                "current_version": current_version,
                "latest_version": latest_version,
                "latest_tag": latest_tag,
                "update_available": update_available,
                "release_url": html_url,
                "download_url": download_url,
                "release_notes": body,
            }
        except Exception as exc:
            return {
                "current_version": current_version,
                "update_available": False,
                "error": str(exc),
            }

    def get_state(self):
        with self._lock:
            if self._active_log is None:
                return {
                    "loaded": False,
                    "is_sublog": False,
                    "file_name": None,
                    "file_path": None,
                    "total_cases": 0,
                    "original_cases": 0,
                    "total_events": 0,
                    "unique_activities": 0,
                    "unique_variants": 0,
                    "filter_stack_count": 0,
                    "activities": [],
                    "lifecycles": ["any"],
                    "columns": [],
                    "has_resource": False,
                    "has_lifecycle": False,
                    "mapping": {},
                    "presets": AnalysisPresetFactory.get_fbpm_chapter11_presets(),
                }

            log = self._active_log
            orig = self._original_log or log
            return sanitize_json({
                "loaded": True,
                "is_sublog": log is not orig,
                "file_name": log.get_file_name(),
                "file_path": log.get_file_path(),
                "total_cases": log.get_total_cases(),
                "original_cases": orig.get_total_cases(),
                "total_events": log.get_total_events(),
                "unique_activities": len(log.get_unique_activities()),
                "unique_variants": log.get_unique_variant_count(),
                "filter_stack_count": self._filter_stack.get_step_count(),
                "activities": log.get_unique_activities(),
                "lifecycles": ["any"] + log.get_unique_lifecycles(),
                "columns": log.get_available_columns(),
                "has_resource": log.has_resource(),
                "has_lifecycle": log.has_lifecycle(),
                "mapping": {
                    "case_column": log.get_case_column(),
                    "activity_column": log.get_activity_column(),
                    "timestamp_column": log.get_timestamp_column(),
                    "lifecycle_column": log.get_lifecycle_column(),
                    "resource_column": log.get_resource_column(),
                },
                "presets": AnalysisPresetFactory.get_fbpm_chapter11_presets(),
            })

    def _reset_derived_state(self):
        self._latest_analysis = None
        self._latest_analyzer = None
        self._latest_filter_step = None
        self._suite_results = []
        self._latest_map_data = None
        self._discovery_results = {}
        self._current_algo = None

    def load_file(self, file_path):
        event_log = self._loader.load_from_file(file_path)
        with self._lock:
            self._original_log = event_log
            self._active_log = event_log
            self._filter_stack.clear()
            self._reset_derived_state()
        return self.get_overview_summary()

    def restore_original_log(self):
        with self._lock:
            if self._original_log is None:
                raise ValueError("No event log loaded.")
            self._active_log = self._original_log
            self._filter_stack.clear()
            self._reset_derived_state()
        return self.get_overview_summary()

    def remap_columns(
        self,
        case_column,
        activity_column,
        timestamp_column,
        lifecycle_column=None,
        resource_column=None,
    ):
        with self._lock:
            if self._original_log is None:
                raise ValueError("No event log loaded.")
            remapped = self._loader.remap_log(
                event_log=self._original_log,
                case_column=case_column,
                activity_column=activity_column,
                timestamp_column=timestamp_column,
                lifecycle_column=lifecycle_column,
                resource_column=resource_column,
            )
            self._original_log = remapped
            self._active_log = remapped
            self._filter_stack.clear()
            self._reset_derived_state()
        return self.get_overview_summary()

    def _require_active_log(self):
        if self._active_log is None:
            raise ValueError("No event log loaded. Click 'Import XES...' first.")
        return self._active_log

    def get_overview_summary(self):
        with self._lock:
            log = self._require_active_log()
            summary = self._overview_calc.build_summary(log)
            activity_df = self._overview_calc.build_activity_frequency_table(log)
            attr_df = self._overview_calc.build_attribute_info_table(log)
            preview_cols = log.get_available_columns()[:8]
            sample_rows = dataframe_to_records(log.get_dataframe(), columns=preview_cols, limit=8)
            return sanitize_json({
                "state": self.get_state(),
                "summary": summary,
                "activities": dataframe_to_records(activity_df, limit=500),
                "attributes": dataframe_to_records(attr_df, limit=300),
                "sample_preview": {"columns": preview_cols, "rows": sample_rows},
            })

    def get_overview_cases(self, search="", sort_mode="original", page=0, page_size=100):
        with self._lock:
            log = self._require_active_log()
            df = self._explorer.filter_cases_by_query(log.get_case_durations_ref(), search)
            if not df.empty:
                if sort_mode == "longest":
                    df = df.sort_values(by=["duration_seconds", "case_id"], ascending=[False, True])
                elif sort_mode == "shortest":
                    df = df.sort_values(by=["duration_seconds", "case_id"], ascending=[True, True])
            return self._paginate_df(
                df,
                columns=["case_id", "variant_name", "event_count", "duration_days", "start_time", "end_time"],
                page=page,
                page_size=page_size,
            )

    def get_overview_variants(self, page=0, page_size=100):
        with self._lock:
            log = self._require_active_log()
            return self._paginate_df(
                log.get_variants_summary_ref(),
                columns=["variant_name", "case_count", "case_share_pct", "mean_duration_days", "variant_trace"],
                page=page,
                page_size=page_size,
            )

    def get_overview_resources(self):
        with self._lock:
            log = self._require_active_log()
            res_df = self._overview_calc.build_resource_frequency_table(log)
            return sanitize_json({
                "has_resource": log.has_resource(),
                "resource_column": log.get_resource_column(),
                "rows": dataframe_to_records(res_df, limit=500),
            })

    def get_overview_attribute_values(self, column_name="", search="", max_values=500):
        with self._lock:
            log = self._require_active_log()
            col = column_name or log.get_activity_column()
            dist_df, total_unique = self._overview_calc.build_attribute_value_distribution(
                log, col, max_values=5000
            )
            if search and not dist_df.empty:
                mask = dist_df["value"].astype(str).str.lower().str.contains(search.lower(), regex=False)
                dist_df = dist_df.loc[mask]
            return sanitize_json({
                "column": col,
                "total_unique": total_unique,
                "matched_count": int(len(dist_df)),
                "rows": dataframe_to_records(dist_df, limit=int(max_values)),
            })

    def build_process_map(
        self,
        metric_mode="frequency_abs",
        activity_pct=100,
        path_pct=20,
        rankdir="LR",
        renderer="Auto",
    ):
        self._cancel_event.clear()
        with self._lock:
            log = self._require_active_log()
            map_data = self._map_builder.build_map(
                event_log=log,
                metric_mode=metric_mode,
                activity_pct=int(activity_pct),
                path_pct=int(path_pct),
            )
            self._latest_map_data = map_data
            renderer_impl = ProcessMapRendererFactory.create_renderer(
                preferred=renderer,
                rankdir=rankdir,
            )
            if hasattr(renderer_impl, "render_to_svg_string"):
                svg_text = renderer_impl.render_to_svg_string(map_data)
            else:
                svg_text = self._render_to_svg_string(
                    lambda out_path: renderer_impl.render_to_file(map_data, out_path, dpi=115)
                )
            return sanitize_json({
                "svg": svg_text,
                "summary_text": map_data.build_summary_text(),
                "renderer_name": renderer_impl.get_renderer_name(),
                "activity_count": len(map_data.get_activities()),
                "edge_count": len(map_data.get_edges()),
                "hidden_cases": map_data.get_hidden_case_count(),
                "total_cases": map_data.get_total_cases(),
            })

    def export_process_map(
        self,
        output_path,
        metric_mode="frequency_abs",
        activity_pct=100,
        path_pct=20,
        rankdir="LR",
        renderer="Auto",
    ):
        with self._lock:
            log = self._require_active_log()
            map_data = self._map_builder.build_map(
                event_log=log,
                metric_mode=metric_mode,
                activity_pct=int(activity_pct),
                path_pct=int(path_pct),
            )
            renderer_impl = ProcessMapRendererFactory.create_renderer(
                preferred=renderer,
                rankdir=rankdir,
            )
            saved_path = renderer_impl.render_to_file(map_data, output_path, dpi=180)
            return {"saved_path": saved_path}

    def run_query(self, payload):
        with self._lock:
            log = self._require_active_log()
            rule_type = payload.get("rule_type", "all_cases")
            params = dict(payload.get("params") or {})
            custom_title = payload.get("custom_title")
            if custom_title:
                params["custom_title"] = custom_title

            analyzer = AnalysisPresetFactory.build_analyzer(rule_type=rule_type, **params)
            step = FilterStep(rule_type=rule_type, params=params, label=analyzer.get_title())
            result = analyzer.run(log)

            self._latest_analyzer = analyzer
            self._latest_filter_step = step
            self._latest_analysis = result
            self._suite_results = []

            if payload.get("add_to_stack"):
                self._filter_stack.add_step(step)
                return self._apply_stack_locked(extra_query=self._format_analysis_response(result))

            if payload.get("use_as_active_log"):
                sublog = analyzer.build_sublog(log, result)
                self._filter_stack.add_step(step)
                self._active_log = sublog
                self._latest_map_data = None
                self._discovery_results = {}
                self._current_algo = None
                resp = self._format_analysis_response(result)
                resp["state"] = self.get_state()
                return resp

            return self._format_analysis_response(result)

    def run_fbpm_suite(self):
        with self._lock:
            log = self._require_active_log()
            analyzers = AnalysisPresetFactory.build_fbpm_suite(log.get_unique_activities())
            suite_rows = []
            self._suite_results = []
            for analyzer in analyzers:
                result = analyzer.run(log)
                self._suite_results.append((analyzer, result))
                suite_rows.append(result.to_summary_dict())
            if self._suite_results:
                self._latest_analyzer, self._latest_analysis = self._suite_results[0]
            return sanitize_json({
                "suite_rows": suite_rows,
                "first_result": (
                    self._format_analysis_response(self._latest_analysis)
                    if self._latest_analysis is not None
                    else None
                ),
            })

    def export_query_result(self, kind, output_path):
        with self._lock:
            log = self._require_active_log()
            if kind == "xes":
                if self._latest_analyzer is not None and self._latest_analysis is not None:
                    target_log = self._latest_analyzer.build_sublog(log, self._latest_analysis)
                else:
                    target_log = log
                return {"saved_path": XesSublogExporter().export(target_log, output_path)}

            if kind == "summary_csv":
                if self._suite_results:
                    data = [res for _a, res in self._suite_results]
                elif self._latest_analysis is not None:
                    data = self._latest_analysis
                else:
                    raise ValueError("Run a query before exporting summary CSV.")
                return {"saved_path": SummaryCsvExporter().export(data, output_path)}

            if kind == "cases_csv":
                if self._latest_analysis is None:
                    raise ValueError("Run a query before exporting matched cases CSV.")
                return {"saved_path": CaseListCsvExporter().export(self._latest_analysis, output_path)}

            raise ValueError(f"Unsupported query export kind: {kind}")

    def get_filter_stack(self):
        with self._lock:
            return sanitize_json({
                "steps": [step.to_dict() for step in self._filter_stack.get_steps()],
                "state": self.get_state(),
            })

    def mutate_filter_stack(self, action, index=None):
        with self._lock:
            if self._original_log is None:
                raise ValueError("No event log loaded.")
            if action == "move_up" and index is not None:
                self._filter_stack.move_up(int(index))
            elif action == "move_down" and index is not None:
                self._filter_stack.move_down(int(index))
            elif action == "remove" and index is not None:
                self._filter_stack.remove_step(int(index))
            elif action == "clear":
                self._filter_stack.clear()
            else:
                raise ValueError(f"Unknown filter stack action: {action}")
            return self._apply_stack_locked()

    def save_filter_stack(self, output_path):
        with self._lock:
            if self._filter_stack.is_empty():
                raise ValueError("Filter stack is empty; add at least one filter step before saving.")
            saved = self._filter_stack.save_to_file(output_path)
            return {"saved_path": saved}

    def load_filter_stack(self, input_path):
        with self._lock:
            if self._original_log is None:
                raise ValueError("Load an XES event log before loading a filter stack.")
            loaded = FilterStack.load_from_file(input_path)
            self._filter_stack = loaded
            return self._apply_stack_locked()

    def _apply_stack_locked(self, extra_query=None):
        if self._filter_stack.is_empty():
            self._active_log = self._original_log
            summaries = []
        else:
            filtered_log, summaries = self._filter_stack.apply_to_log(self._original_log)
            self._active_log = filtered_log
        self._latest_map_data = None
        self._discovery_results = {}
        self._current_algo = None
        payload = sanitize_json({
            "steps": [step.to_dict() for step in self._filter_stack.get_steps()],
            "summaries": summaries,
            "state": self.get_state(),
        })
        if extra_query is not None:
            payload["query_result"] = extra_query
        return payload

    def get_cases_list(self, source="all", variant="", search="", page=0, page_size=100):
        with self._lock:
            log = self._require_active_log()
            variants_df = log.get_variants_summary_ref()
            variants = [{"variant_name": "Complete Log", "case_count": log.get_total_cases()}]
            if variants_df is not None and not variants_df.empty:
                variants.extend(
                    dataframe_to_records(variants_df[["variant_name", "case_count"]], limit=500)
                )

            if source == "analysis" and self._latest_analysis is not None:
                source_df = self._latest_analysis.get_matched_cases_ref()
            else:
                source_df = log.get_case_durations_ref()

            if variant and variant != "Complete Log" and not source_df.empty and "variant_name" in source_df.columns:
                source_df = source_df[source_df["variant_name"] == variant]

            filtered_df = self._explorer.filter_cases_by_query(source_df, search)
            paged = self._paginate_df(
                filtered_df,
                columns=["case_id", "variant_name", "event_count", "duration_days"],
                page=page,
                page_size=page_size,
            )
            paged["variants"] = variants
            return sanitize_json(paged)

    def get_case_detail(self, case_id):
        with self._lock:
            log = self._require_active_log()
            summary = self._explorer.get_case_summary(log, case_id)
            if summary is None:
                raise ValueError(f"Case '{case_id}' was not found in the active log.")
            trace_df = self._explorer.get_case_trace(log, case_id)
            evidence_df = self._explorer.get_evidence_for_case(self._latest_analysis, case_id)

            highlight_steps = set()
            highlight_timestamps = set()
            if not evidence_df.empty:
                if "first_step" in evidence_df.columns:
                    highlight_steps.update(int(x) for x in evidence_df["first_step"].dropna())
                if "second_step" in evidence_df.columns:
                    highlight_steps.update(int(x) for x in evidence_df["second_step"].dropna())
                if "timestamp" in evidence_df.columns:
                    highlight_timestamps.update(str(x) for x in evidence_df["timestamp"].dropna())

            events = []
            for row in dataframe_to_records(trace_df):
                row["is_evidence"] = (
                    (row.get("step") in highlight_steps)
                    or (str(row.get("timestamp")) in highlight_timestamps)
                )
                events.append(row)

            return sanitize_json({
                "summary": summary,
                "events": events,
                "evidence_rows": dataframe_to_records(evidence_df),
                "analysis_title": (
                    self._latest_analysis.get_analysis_title()
                    if self._latest_analysis is not None
                    else None
                ),
            })

    def run_discovery(
        self,
        algorithm="Alpha Miner",
        param_value=0.2,
        scope="full",
        subset_size=200,
        rankdir="LR",
        renderer="auto",
    ):
        with self._lock:
            target_log = self._resolve_discovery_log(scope, subset_size)
            miner = _build_miner(algorithm, param_value)
            disc_result = _discover_from_slim_df(
                miner=miner,
                slim_df=target_log.get_slim_dataframe(),
                case_col=target_log.get_case_column(),
                activity_col=target_log.get_activity_column(),
                timestamp_col=target_log.get_timestamp_column(),
                dataset_label=target_log.get_file_name(),
            )
            self._discovery_results[algorithm] = disc_result
            self._current_algo = algorithm
            svg_text, renderer_name = self._render_discovery_svg(disc_result, rankdir, renderer)
            return sanitize_json({
                "svg": svg_text,
                "renderer_name": renderer_name,
                "model": self._serialize_discovery_result(disc_result),
            })

    def evaluate_discovery(
        self,
        algorithm=None,
        scope="full",
        subset_size=200,
        timeout_seconds=20,
        fast_eval=True,
    ):
        with self._lock:
            algo_key = algorithm or self._current_algo
            if not algo_key or algo_key not in self._discovery_results:
                raise ValueError("Run Process Discovery before evaluating a model.")
            disc_result = self._discovery_results[algo_key]
            target_log = self._resolve_discovery_log(scope, subset_size)
            self._evaluator.check_soundness(
                disc_result,
                timeout_seconds=int(timeout_seconds),
            )
            self._evaluator.evaluate_quality(
                event_log=target_log,
                discovery_result=disc_result,
                timeout_seconds=int(timeout_seconds),
                skip_precision_if_unsound=bool(fast_eval),
                eval_max_cases=1000 if fast_eval else None,
            )
            return sanitize_json({
                "model": self._serialize_discovery_result(disc_result),
            })

    def compare_all_miners(
        self,
        heuristics_dep=0.5,
        inductive_noise=0.2,
        scope="full",
        subset_size=200,
        timeout_seconds=20,
        fast_eval=True,
        rankdir="LR",
        renderer="auto",
    ):
        self._cancel_event.clear()
        with self._lock:
            target_log = self._resolve_discovery_log(scope, subset_size)
            slim_df = target_log.get_slim_dataframe()
            case_col = target_log.get_case_column()
            act_col = target_log.get_activity_column()
            ts_col = target_log.get_timestamp_column()
            label = target_log.get_file_name()

            eval_df = slim_df
            eval_note = None
            if fast_eval:
                eval_df, sampled_cnt, total_cnt = self._evaluator.sample_slim_df_for_eval(
                    slim_df, case_col, max_cases=1000
                )
                if sampled_cnt < total_cnt:
                    eval_note = f"Evaluated on {sampled_cnt:,} of {total_cnt:,} cases (Fast Eval sample)"
            pm4py_event_log = self._evaluator.prepare_pm4py_event_log(eval_df, case_col, act_col, ts_col)

            miners = [
                _build_miner("Alpha Miner", 0.0),
                _build_miner("Heuristics Miner", heuristics_dep),
                _build_miner("Inductive Miner", inductive_noise),
            ]
            rows = []
            first_result = None
            for miner in miners:
                if self._cancel_event.is_set():
                    raise RuntimeError("Operation cancelled by user.")
                disc_result = _discover_from_slim_df(miner, slim_df, case_col, act_col, ts_col, label)
                if self._cancel_event.is_set():
                    raise RuntimeError("Operation cancelled by user.")
                self._evaluator.check_soundness(disc_result, timeout_seconds=int(timeout_seconds))
                if self._cancel_event.is_set():
                    raise RuntimeError("Operation cancelled by user.")
                metrics = self._evaluator.evaluate_quality_on_slim_df(
                    slim_df=eval_df,
                    case_column=case_col,
                    activity_column=act_col,
                    timestamp_column=ts_col,
                    discovery_result=disc_result,
                    pm4py_event_log=pm4py_event_log,
                    timeout_seconds=int(timeout_seconds),
                    skip_precision_if_unsound=bool(fast_eval),
                )
                if eval_note:
                    details = metrics.get_fitness_details()
                    details["eval_sample_note"] = eval_note
                    metrics._fitness_details = details
                self._discovery_results[miner.get_name()] = disc_result
                if first_result is None:
                    first_result = disc_result
                rows.append(self._serialize_discovery_result(disc_result))

            self._current_algo = first_result.get_algorithm_name() if first_result else None
            svg_text, renderer_name = self._render_discovery_svg(first_result, rankdir, renderer)
            return sanitize_json({
                "comparison_rows": rows,
                "active_model": rows[0] if rows else None,
                "svg": svg_text,
                "renderer_name": renderer_name,
            })

    def render_existing_model(self, algorithm, rankdir="LR", renderer="auto"):
        with self._lock:
            if algorithm not in self._discovery_results:
                raise ValueError(f"Model '{algorithm}' has not been discovered yet.")
            disc_result = self._discovery_results[algorithm]
            self._current_algo = algorithm
            svg_text, renderer_name = self._render_discovery_svg(disc_result, rankdir, renderer)
            return sanitize_json({
                "svg": svg_text,
                "renderer_name": renderer_name,
                "model": self._serialize_discovery_result(disc_result),
            })

    def export_discovery(self, kind, output_path, algorithm=None, rankdir="LR", renderer="auto"):
        with self._lock:
            algo_key = algorithm or self._current_algo
            if not algo_key or algo_key not in self._discovery_results:
                raise ValueError("Discover a Petri net first before exporting.")
            disc_result = self._discovery_results[algo_key]
            if kind in ("png", "svg"):
                renderer_impl = PetriNetRendererFactory.create_renderer(
                    preferred=renderer.lower(),
                    rankdir=rankdir,
                )
                return {"saved_path": renderer_impl.render_to_file(disc_result, output_path, dpi=180)}
            if kind == "pnml":
                return {"saved_path": PnmlModelExporter().export(disc_result, output_path)}
            if kind == "csv":
                target = list(self._discovery_results.values())
                return {"saved_path": DiscoveryMetricsCsvExporter().export(target, output_path)}
            if kind == "json":
                payload = {
                    "discovery_result": disc_result,
                    "filter_stack": self._filter_stack,
                    "environment": self._overview_calc.get_environment_info(),
                }
                return {"saved_path": RunSummaryJsonExporter().export(payload, output_path)}
            raise ValueError(f"Unsupported discovery export kind: {kind}")

    def _resolve_discovery_log(self, scope, subset_size):
        log = self._require_active_log()
        if str(scope).lower() == "subset":
            return log.create_case_subset(int(subset_size))
        return log

    def _render_discovery_svg(self, disc_result, rankdir, renderer):
        pref = str(renderer or "auto").lower()
        if pref not in ("auto", "graphviz", "matplotlib"):
            pref = "auto"
        renderer_impl = PetriNetRendererFactory.create_renderer(preferred=pref, rankdir=rankdir)
        svg_text = self._render_to_svg_string(
            lambda out_path: renderer_impl.render_to_file(disc_result, out_path, dpi=120)
        )
        return svg_text, renderer_impl.get_renderer_name()

    @staticmethod
    def _render_to_svg_string(render_callable):
        fd, temp_svg = tempfile.mkstemp(suffix=".svg")
        os.close(fd)
        try:
            render_callable(temp_svg)
            with open(temp_svg, "r", encoding="utf-8", errors="replace") as handle:
                return handle.read()
        finally:
            if os.path.exists(temp_svg):
                try:
                    os.remove(temp_svg)
                except OSError:
                    pass

    @staticmethod
    def _serialize_discovery_result(disc_result):
        soundness = disc_result.get_soundness_result()
        metrics = disc_result.get_quality_metrics()
        return {
            "algorithm": disc_result.get_algorithm_name(),
            "parameters": disc_result.get_parameters(),
            "dataset": disc_result.get_dataset_label(),
            "evaluated_cases": disc_result.get_evaluated_cases(),
            "evaluated_events": disc_result.get_evaluated_events(),
            "discovery_seconds": round(disc_result.get_discovery_seconds(), 4),
            "pm4py_version": disc_result.get_pm4py_version(),
            "places": disc_result.get_place_count(),
            "transitions": disc_result.get_transition_count(),
            "visible_transitions": disc_result.get_visible_transition_count(),
            "silent_transitions": disc_result.get_silent_transition_count(),
            "arcs": disc_result.get_arc_count(),
            "soundness": {
                "status": soundness.get_status_label() if soundness else "Not evaluated",
                "is_sound": soundness.get_is_sound() if soundness else None,
                "diagnostics": soundness.format_diagnostics_text() if soundness else "",
            },
            "metrics": {
                "fitness": metrics.format_metric("fitness") if metrics else "Not evaluated",
                "precision": metrics.format_metric("precision") if metrics else "Not evaluated",
                "generalization": metrics.format_metric("generalization") if metrics else "Not evaluated",
                "simplicity": metrics.format_metric("simplicity") if metrics else "Not evaluated",
                "fitness_details": metrics.get_fitness_details() if metrics else {},
                "errors": metrics.get_errors() if metrics else {},
            },
        }

    def _format_analysis_response(self, result):
        matched_df = result.get_matched_cases_ref()
        evidence_df = result.get_evidence_ref()
        sublog_override = result.get_sublog_override()
        events_preview = []
        if sublog_override is not None:
            events_preview = dataframe_to_records(sublog_override.get_dataframe(), limit=200)
        return sanitize_json({
            "summary": result.to_summary_dict(),
            "rule_description": result.get_rule_description(),
            "notes": result.get_notes(),
            "matched_cases": dataframe_to_records(matched_df, limit=200),
            "evidence_rows": dataframe_to_records(evidence_df, limit=200),
            "events_preview": events_preview,
        })

    @staticmethod
    def _paginate_df(df, columns, page=0, page_size=100):
        if df is None or df.empty:
            return {"rows": [], "page": 0, "total_pages": 1, "total_rows": 0}
        total_rows = int(len(df))
        size = max(1, min(500, int(page_size)))
        total_pages = max(1, (total_rows + size - 1) // size)
        clamped = max(0, min(int(page), total_pages - 1))
        start_idx = clamped * size
        end_idx = min(start_idx + size, total_rows)
        rows = dataframe_to_records(df.iloc[start_idx:end_idx], columns=columns)
        return {
            "rows": rows,
            "page": clamped,
            "total_pages": total_pages,
            "total_rows": total_rows,
            "start_row": start_idx + 1,
            "end_row": end_idx,
        }


def make_handler_class(service, auth_token):
    """construct a BaseHTTPRequestHandler bound to service and auth_token."""

    class PebbleRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def _send_cors_headers(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Pebble-Token")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

        def _send_json(self, status_code, payload):
            body = json.dumps(sanitize_json(payload)).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _check_auth(self):
            if auth_token is None:
                return True
            return self.headers.get("X-Pebble-Token") == auth_token

        def _read_json_body(self):
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            return json.loads(raw) if raw.strip() else {}

        def do_OPTIONS(self):  # noqa: N802
            self.send_response(204)
            self._send_cors_headers()
            self.end_headers()

        def do_GET(self):  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            if path == "/api/health":
                self._send_json(200, {"status": "ok"})
                return
            if not self._check_auth():
                self._send_json(401, {"error": "Unauthorized"})
                return

            qs = parse_qs(parsed.query)
            try:
                if path == "/api/about":
                    self._send_json(200, service.get_about_info())
                elif path == "/api/update-check":
                    self._send_json(200, service.check_for_updates())
                elif path == "/api/state":
                    self._send_json(200, service.get_state())
                elif path == "/api/overview/summary":
                    self._send_json(200, service.get_overview_summary())
                elif path == "/api/overview/cases":
                    self._send_json(
                        200,
                        service.get_overview_cases(
                            search=qs.get("search", [""])[0],
                            sort_mode=qs.get("sort", ["original"])[0],
                            page=int(qs.get("page", [0])[0]),
                            page_size=int(qs.get("page_size", [100])[0]),
                        ),
                    )
                elif path == "/api/overview/variants":
                    self._send_json(
                        200,
                        service.get_overview_variants(
                            page=int(qs.get("page", [0])[0]),
                            page_size=int(qs.get("page_size", [100])[0]),
                        ),
                    )
                elif path == "/api/overview/resources":
                    self._send_json(200, service.get_overview_resources())
                elif path == "/api/overview/attribute-values":
                    self._send_json(
                        200,
                        service.get_overview_attribute_values(
                            column_name=qs.get("column", [""])[0],
                            search=qs.get("search", [""])[0],
                            max_values=int(qs.get("max_values", [500])[0]),
                        ),
                    )
                elif path == "/api/filter-stack":
                    self._send_json(200, service.get_filter_stack())
                elif path == "/api/cases":
                    self._send_json(
                        200,
                        service.get_cases_list(
                            source=qs.get("source", ["all"])[0],
                            variant=qs.get("variant", [""])[0],
                            search=qs.get("search", [""])[0],
                            page=int(qs.get("page", [0])[0]),
                            page_size=int(qs.get("page_size", [100])[0]),
                        ),
                    )
                elif path.startswith("/api/cases/"):
                    case_id = unquote(path[len("/api/cases/"):])
                    self._send_json(200, service.get_case_detail(case_id))
                else:
                    self._send_json(404, {"error": f"Unknown endpoint: {path}"})
            except Exception as error:
                self._send_json(400, {"error": str(error)})

        def do_POST(self):  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            if not self._check_auth():
                self._send_json(401, {"error": "Unauthorized"})
                return

            try:
                body = self._read_json_body()
                if path == "/api/cancel":
                    self._send_json(200, service.request_cancel())
                elif path == "/api/load":
                    self._send_json(200, service.load_file(body.get("file_path", "")))
                elif path == "/api/restore":
                    self._send_json(200, service.restore_original_log())
                elif path == "/api/remap":
                    self._send_json(
                        200,
                        service.remap_columns(
                            case_column=body.get("case_column"),
                            activity_column=body.get("activity_column"),
                            timestamp_column=body.get("timestamp_column"),
                            lifecycle_column=body.get("lifecycle_column"),
                            resource_column=body.get("resource_column"),
                        ),
                    )
                elif path == "/api/map":
                    self._send_json(
                        200,
                        service.build_process_map(
                            metric_mode=body.get("metric_mode", "frequency_abs"),
                            activity_pct=body.get("activity_pct", 100),
                            path_pct=body.get("path_pct", 20),
                            rankdir=body.get("rankdir", "LR"),
                            renderer=body.get("renderer", "Auto"),
                        ),
                    )
                elif path == "/api/map/export":
                    self._send_json(
                        200,
                        service.export_process_map(
                            output_path=body.get("output_path", ""),
                            metric_mode=body.get("metric_mode", "frequency_abs"),
                            activity_pct=body.get("activity_pct", 100),
                            path_pct=body.get("path_pct", 20),
                            rankdir=body.get("rankdir", "LR"),
                            renderer=body.get("renderer", "Auto"),
                        ),
                    )
                elif path == "/api/query":
                    self._send_json(200, service.run_query(body))
                elif path == "/api/query/suite":
                    self._send_json(200, service.run_fbpm_suite())
                elif path == "/api/query/export":
                    self._send_json(
                        200,
                        service.export_query_result(
                            kind=body.get("kind", ""),
                            output_path=body.get("output_path", ""),
                        ),
                    )
                elif path == "/api/filter-stack/mutate":
                    self._send_json(
                        200,
                        service.mutate_filter_stack(
                            action=body.get("action", ""),
                            index=body.get("index"),
                        ),
                    )
                elif path == "/api/filter-stack/save":
                    self._send_json(200, service.save_filter_stack(body.get("output_path", "")))
                elif path == "/api/filter-stack/load":
                    self._send_json(200, service.load_filter_stack(body.get("input_path", "")))
                elif path == "/api/discovery/run":
                    self._send_json(
                        200,
                        service.run_discovery(
                            algorithm=body.get("algorithm", "Alpha Miner"),
                            param_value=body.get("param_value", 0.2),
                            scope=body.get("scope", "full"),
                            subset_size=body.get("subset_size", 200),
                            rankdir=body.get("rankdir", "LR"),
                            renderer=body.get("renderer", "auto"),
                        ),
                    )
                elif path == "/api/discovery/evaluate":
                    self._send_json(
                        200,
                        service.evaluate_discovery(
                            algorithm=body.get("algorithm"),
                            scope=body.get("scope", "full"),
                            subset_size=body.get("subset_size", 200),
                            timeout_seconds=body.get("timeout_seconds", 20),
                            fast_eval=body.get("fast_eval", True),
                        ),
                    )
                elif path == "/api/discovery/compare":
                    self._send_json(
                        200,
                        service.compare_all_miners(
                            heuristics_dep=body.get("heuristics_dep", 0.5),
                            inductive_noise=body.get("inductive_noise", 0.2),
                            scope=body.get("scope", "full"),
                            subset_size=body.get("subset_size", 200),
                            timeout_seconds=body.get("timeout_seconds", 20),
                            fast_eval=body.get("fast_eval", True),
                            rankdir=body.get("rankdir", "LR"),
                            renderer=body.get("renderer", "auto"),
                        ),
                    )
                elif path == "/api/discovery/render":
                    self._send_json(
                        200,
                        service.render_existing_model(
                            algorithm=body.get("algorithm", ""),
                            rankdir=body.get("rankdir", "LR"),
                            renderer=body.get("renderer", "auto"),
                        ),
                    )
                elif path == "/api/discovery/export":
                    self._send_json(
                        200,
                        service.export_discovery(
                            kind=body.get("kind", ""),
                            output_path=body.get("output_path", ""),
                            algorithm=body.get("algorithm"),
                            rankdir=body.get("rankdir", "LR"),
                            renderer=body.get("renderer", "auto"),
                        ),
                    )
                else:
                    self._send_json(404, {"error": f"Unknown endpoint: {path}"})
            except Exception as error:
                self._send_json(400, {"error": str(error)})

    return PebbleRequestHandler


def create_server(port=0, auth_token=None):
    token = auth_token if auth_token is not None else secrets.token_urlsafe(24)
    service = PebbleService()
    handler_cls = make_handler_class(service, token)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler_cls)
    return server, service, token


def main():
    server, _service, token = create_server(port=0)
    bound_port = server.server_address[1]
    print(f"PEBBLE_BACKEND_READY {bound_port} {token}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
