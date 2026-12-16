# abstract exporter hierarchy for saving analysis results, metrics, and sublogs (.csv, .xes, .xes.gz)

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import gzip
import json
import os
import shutil
import tempfile

import pandas as pd


class BaseExporter(ABC):
    """abstract base class for exporting structured results to disk."""

    # methods
    @abstractmethod
    def export(self, data, output_path):
        """write the provided data to output_path and return the saved file path."""

    def _prepare_output_path(self, output_path):
        if not output_path:
            raise ValueError("Output file path cannot be empty.")

        parent_directory = os.path.dirname(os.path.abspath(output_path))
        if parent_directory and not os.path.exists(parent_directory):
            os.makedirs(parent_directory, exist_ok=True)
        return output_path


class SummaryCsvExporter(BaseExporter):
    """exports one or more AnalysisResult summaries into a single csv file."""

    # methods
    def export(self, data, output_path):
        target_path = self._prepare_output_path(output_path)

        results_list = data if isinstance(data, list) else [data]
        summary_rows = [result.to_summary_dict() for result in results_list]
        summary_df = pd.DataFrame(summary_rows)
        summary_df.to_csv(target_path, index=False)
        return target_path


class CaseListCsvExporter(BaseExporter):
    """exports the matched cases (and optional evidence) of an AnalysisResult to csv."""

    # methods
    def export(self, data, output_path):
        target_path = self._prepare_output_path(output_path)
        matched_cases_df = data.get_matched_cases_df()
        matched_cases_df.to_csv(target_path, index=False)
        return target_path


class DiscoveryMetricsCsvExporter(BaseExporter):
    """exports discovery metadata, soundness, and quality metrics for one or more models."""

    # methods
    def export(self, data, output_path):
        target_path = self._prepare_output_path(output_path)
        results_list = data if isinstance(data, list) else [data]

        rows = []
        for discovery_result in results_list:
            soundness = discovery_result.get_soundness_result()
            metrics = discovery_result.get_quality_metrics()
            rows.append({
                "Algorithm": discovery_result.get_algorithm_name(),
                "Dataset": discovery_result.get_dataset_label(),
                "Parameters": str(discovery_result.get_parameters()),
                "Evaluated Cases": discovery_result.get_evaluated_cases(),
                "Evaluated Events": discovery_result.get_evaluated_events(),
                "Discovery Time (s)": round(discovery_result.get_discovery_seconds(), 4),
                "PM4Py Version": discovery_result.get_pm4py_version(),
                "Places": discovery_result.get_place_count(),
                "Transitions": discovery_result.get_transition_count(),
                "Visible Transitions": discovery_result.get_visible_transition_count(),
                "Silent Transitions": discovery_result.get_silent_transition_count(),
                "Arcs": discovery_result.get_arc_count(),
                "Soundness": soundness.get_status_label() if soundness else "Not evaluated",
                "Fitness (log_fitness)": metrics.format_metric("fitness") if metrics else "Not evaluated",
                "Precision": metrics.format_metric("precision") if metrics else "Not evaluated",
                "Generalization": metrics.format_metric("generalization") if metrics else "Not evaluated",
                "Simplicity": metrics.format_metric("simplicity") if metrics else "Not evaluated",
            })

        pd.DataFrame(rows).to_csv(target_path, index=False)
        return target_path


class XesSublogExporter(BaseExporter):
    """exports an EventLogData object to a valid .xes or .xes.gz file using pm4py."""

    # methods
    def export(self, data, output_path):
        if data is None:
            raise ValueError("No event log data available to export.")

        import pm4py

        target_path = self._prepare_output_path(output_path)
        dataframe = data.get_dataframe()
        order_col = data.get_order_column()
        local_ts_col = data.get_local_timestamp_column()
        case_col = data.get_case_column()

        drop_columns = [
            col
            for col in (order_col, local_ts_col)
            if col and col in dataframe.columns
        ]
        if drop_columns:
            export_df = dataframe.drop(columns=drop_columns).copy()
        else:
            export_df = dataframe.copy()

        if target_path.lower().endswith(".gz"):
            file_descriptor, temp_xes_path = tempfile.mkstemp(suffix=".xes")
            os.close(file_descriptor)
            try:
                pm4py.write_xes(
                    export_df,
                    temp_xes_path,
                    case_id_key=case_col,
                )
                with open(temp_xes_path, "rb") as src, gzip.open(target_path, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            finally:
                if os.path.exists(temp_xes_path):
                    os.remove(temp_xes_path)
            return target_path

        if not target_path.lower().endswith(".xes"):
            target_path = target_path + ".xes"

        pm4py.write_xes(
            export_df,
            target_path,
            case_id_key=case_col,
        )
        return target_path


class PnmlModelExporter(BaseExporter):
    """exports a DiscoveryResult Petri net and markings to standard .pnml format."""

    # methods
    def export(self, data, output_path):
        if data is None:
            raise ValueError("No discovered Petri net available to export.")

        import pm4py

        target_path = self._prepare_output_path(output_path)
        if not target_path.lower().endswith(".pnml"):
            target_path = target_path + ".pnml"

        pm4py.write_pnml(
            data.get_petri_net(),
            data.get_initial_marking(),
            data.get_final_marking(),
            target_path,
        )
        return target_path


class RunSummaryJsonExporter(BaseExporter):
    """exports a reproducible JSON run summary for a DiscoveryResult (and optional filter stack)."""

    SCHEMA_NAME = "pebble.run_summary"
    SCHEMA_VERSION = 1

    # methods
    def export(self, data, output_path):
        if data is None:
            raise ValueError("No discovery result available to export.")

        if isinstance(data, dict):
            discovery_result = data.get("discovery_result")
            filter_stack = data.get("filter_stack")
            env_info = data.get("environment")
        else:
            discovery_result = data
            filter_stack = None
            env_info = None

        if discovery_result is None:
            raise ValueError("No discovery result available to export.")

        target_path = self._prepare_output_path(output_path)
        if not target_path.lower().endswith(".json"):
            target_path = target_path + ".json"

        soundness = discovery_result.get_soundness_result()
        metrics = discovery_result.get_quality_metrics()

        payload = {
            "schema": self.SCHEMA_NAME,
            "version": self.SCHEMA_VERSION,
            "exported_at_utc": datetime.now(timezone.utc).isoformat(),
            "dataset": {
                "label": discovery_result.get_dataset_label(),
                "evaluated_cases": discovery_result.get_evaluated_cases(),
                "evaluated_events": discovery_result.get_evaluated_events(),
            },
            "discovery": {
                "algorithm": discovery_result.get_algorithm_name(),
                "parameters": discovery_result.get_parameters(),
                "discovery_seconds": round(discovery_result.get_discovery_seconds(), 4),
                "pm4py_version": discovery_result.get_pm4py_version(),
                "structure": {
                    "places": discovery_result.get_place_count(),
                    "transitions": discovery_result.get_transition_count(),
                    "visible_transitions": discovery_result.get_visible_transition_count(),
                    "silent_transitions": discovery_result.get_silent_transition_count(),
                    "arcs": discovery_result.get_arc_count(),
                },
            },
            "evaluation": {
                "soundness": {
                    "status": soundness.get_status_label() if soundness else "Not evaluated",
                    "is_sound": soundness.get_is_sound() if soundness else None,
                    "diagnostics": soundness.get_diagnostics() if soundness else [],
                    "error": soundness.get_error_message() if soundness else None,
                },
                "metrics": {
                    "fitness": metrics.get_fitness() if metrics else None,
                    "precision": metrics.get_precision() if metrics else None,
                    "generalization": metrics.get_generalization() if metrics else None,
                    "simplicity": metrics.get_simplicity() if metrics else None,
                    "fitness_details": metrics.get_fitness_details() if metrics else {},
                    "errors": metrics.get_errors() if metrics else {},
                },
            },
            "filter_stack": filter_stack.to_json_dict() if filter_stack is not None else None,
            "environment": env_info,
        }

        with open(target_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        return target_path
