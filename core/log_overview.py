# computes dataset-level overview statistics, activity frequencies, and environment info

import platform
import sys

import pandas as pd


class LogOverviewCalculator:
    """generates summary metrics and frequency tables for any EventLogData."""

    # methods
    def build_summary(self, event_log):
        """return a dictionary of core dataset metrics."""
        dataframe = event_log.get_dataframe()
        case_durations = event_log.get_case_durations_ref()
        timestamp_column = event_log.get_timestamp_column()

        start_timestamp = dataframe[timestamp_column].min()
        end_timestamp = dataframe[timestamp_column].max()

        mean_duration_days = float(case_durations["duration_days"].mean())
        median_duration_days = float(case_durations["duration_days"].median())
        min_duration_days = float(case_durations["duration_days"].min())
        max_duration_days = float(case_durations["duration_days"].max())

        return {
            "file_name": event_log.get_file_name(),
            "file_path": event_log.get_file_path(),
            "total_cases": event_log.get_total_cases(),
            "total_events": event_log.get_total_events(),
            "unique_activities": len(event_log.get_unique_activities()),
            "unique_variants": event_log.get_unique_variant_count(),
            "longest_case": event_log.get_longest_case(),
            "shortest_case": event_log.get_shortest_case(),
            "start_timestamp": str(start_timestamp),
            "end_timestamp": str(end_timestamp),
            "mean_cycle_time_days": mean_duration_days,
            "median_cycle_time_days": median_duration_days,
            "min_cycle_time_days": min_duration_days,
            "max_cycle_time_days": max_duration_days,
            "has_lifecycle": event_log.has_lifecycle(),
            "has_resource": event_log.has_resource(),
            "dropped_rows": event_log.get_dropped_row_count(),
            "case_column": event_log.get_case_column(),
            "activity_column": event_log.get_activity_column(),
            "timestamp_column": event_log.get_timestamp_column(),
            "lifecycle_column": event_log.get_lifecycle_column() or "Not present",
            "resource_column": event_log.get_resource_column() or "Not present",
            "available_attributes": event_log.get_available_columns(),
        }

    def build_variants_table(self, event_log):
        """return a dataframe of ranked case variants and their frequency/duration."""
        return event_log.get_variants_summary_df()

    def build_activity_frequency_table(self, event_log):
        """return a dataframe counting events and unique cases per activity."""
        dataframe = event_log.get_dataframe()
        activity_column = event_log.get_activity_column()
        case_column = event_log.get_case_column()
        total_events = event_log.get_total_events()
        total_cases = event_log.get_total_cases()

        grouped = dataframe.groupby(activity_column, sort=False).agg(
            event_count=(activity_column, "size"),
            case_count=(case_column, "nunique"),
        )
        grouped = grouped.reset_index().rename(columns={activity_column: "activity"})
        grouped["event_share_pct"] = (
            (grouped["event_count"] / total_events) * 100.0 if total_events > 0 else 0.0
        )
        grouped["case_coverage_pct"] = (
            (grouped["case_count"] / total_cases) * 100.0 if total_cases > 0 else 0.0
        )
        grouped = grouped.sort_values(
            by=["event_count", "activity"],
            ascending=[False, True],
        )
        return grouped.reset_index(drop=True)

    def build_attribute_info_table(self, event_log):
        """describe every available column, its dtype, non-null count, and unique count."""
        dataframe = event_log.get_dataframe()
        total_rows = len(dataframe)
        rows = []

        for column_name in event_log.get_available_columns():
            series = dataframe[column_name]
            non_null_count = int(series.notna().sum())
            missing_pct = (
                ((total_rows - non_null_count) / total_rows) * 100.0
                if total_rows > 0
                else 0.0
            )
            rows.append({
                "attribute": column_name,
                "dtype": str(series.dtype),
                "non_null_count": non_null_count,
                "missing_pct": round(missing_pct, 2),
                "unique_values": int(series.nunique(dropna=True)),
            })

        return pd.DataFrame(rows)

    def get_environment_info(self):
        """return runtime dependency versions for reproducibility and about dialog."""
        try:
            import pm4py
            pm4py_version = getattr(pm4py, "__version__", "unknown")
        except Exception:
            pm4py_version = "not installed"

        try:
            import matplotlib
            matplotlib_version = matplotlib.__version__
        except Exception:
            matplotlib_version = "not installed"

        return {
            "python_version": sys.version.split()[0],
            "platform": platform.platform(),
            "pm4py_version": pm4py_version,
            "pandas_version": pd.__version__,
            "matplotlib_version": matplotlib_version,
        }
