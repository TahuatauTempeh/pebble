# abstract exporter hierarchy for saving analysis results, metrics, and sublogs (.csv, .xes, .xes.gz)

from abc import ABC, abstractmethod
import gzip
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
