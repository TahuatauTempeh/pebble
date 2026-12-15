# abstract base class for all case-level event log analyzers
# uses the template method pattern so every subclass returns a consistent AnalysisResult
# and always computes cycle times from unmodified full traces unless overridden

from abc import ABC, abstractmethod

import pandas as pd

from models.analysis_result import AnalysisResult


class BaseCaseAnalyzer(ABC):
    """abstract base class defining the shared workflow for case-level analyses."""

    # constructor
    def __init__(self, custom_title=None):
        # attributes
        self._custom_title = custom_title

    # getters
    def get_custom_title(self):
        return self._custom_title

    @abstractmethod
    def get_default_title(self):
        """return a readable default title describing this analyzer."""

    def get_title(self):
        return self._custom_title if self._custom_title else self.get_default_title()

    @abstractmethod
    def get_rule_description(self):
        """return a human-readable explanation of the applied filtering rule."""

    @abstractmethod
    def get_parameters(self):
        """return a dictionary of parameters configured on this analyzer."""

    def get_duration_metric_label(self):
        """return the label for the primary duration metric reported by this analyzer."""
        return "Cycle Time"

    def _get_duration_column(self):
        """return which column in matched_cases_df provides mean/median duration."""
        return "duration_days"

    # methods
    def run(self, event_log):
        """execute the analysis on event_log and return an encapsulated AnalysisResult."""
        if event_log is None:
            raise ValueError("No event log loaded.")

        total_case_count = event_log.get_total_cases()
        case_durations_df = event_log.get_case_durations_ref()

        matched_case_ids, extra_case_df, evidence_df, notes = self._find_matches(event_log)
        unique_matched_ids = set(str(case_id) for case_id in matched_case_ids)

        # filter full-trace durations so event-level rules never distort cycle time
        matched_cases_df = case_durations_df[
            case_durations_df["case_id"].isin(unique_matched_ids)
        ].copy()

        if extra_case_df is not None and not extra_case_df.empty:
            extra_copy = extra_case_df.copy()
            extra_copy["case_id"] = extra_copy["case_id"].astype(str)
            matched_cases_df = matched_cases_df.merge(
                extra_copy,
                on="case_id",
                how="left",
            )

        matched_cases_df = matched_cases_df.reset_index(drop=True)
        matched_case_count = len(matched_cases_df)

        duration_col = self._get_duration_column()
        if duration_col not in matched_cases_df.columns:
            duration_col = "duration_days"

        if matched_case_count > 0:
            mean_cycle_time_days = float(matched_cases_df[duration_col].mean())
            median_cycle_time_days = float(matched_cases_df[duration_col].median())
            unique_variant_count = (
                int(matched_cases_df["variant_trace"].nunique())
                if "variant_trace" in matched_cases_df.columns
                else 0
            )
        else:
            mean_cycle_time_days = None
            median_cycle_time_days = None
            unique_variant_count = 0

        return AnalysisResult(
            analysis_title=self.get_title(),
            rule_description=self.get_rule_description(),
            parameters=self.get_parameters(),
            matched_case_count=matched_case_count,
            total_case_count=total_case_count,
            mean_cycle_time_days=mean_cycle_time_days,
            median_cycle_time_days=median_cycle_time_days,
            matched_cases_df=matched_cases_df,
            evidence_df=evidence_df if evidence_df is not None else pd.DataFrame(),
            notes=notes,
            unique_variant_count=unique_variant_count,
            duration_metric_label=self.get_duration_metric_label(),
        )

    def build_sublog(self, event_log, analysis_result):
        """build a filtered EventLogData sublog representing the result of this analysis."""
        if event_log is None or analysis_result is None:
            raise ValueError("Run an analysis before creating a sublog.")

        override = analysis_result.get_sublog_override()
        if override is not None:
            return override

        matched_df = analysis_result.get_matched_cases_ref()
        if matched_df.empty:
            raise ValueError("Cannot build sublog: zero cases matched this analysis.")

        return event_log.create_sublog_from_case_ids(
            case_ids=matched_df["case_id"].tolist(),
            label_suffix=self.get_title(),
        )

    @abstractmethod
    def _find_matches(self, event_log):
        """identify matching case IDs, optional extra case columns, evidence rows, and notes."""

    @staticmethod
    def _build_event_evidence_table(event_log, filtered_events_df):
        """convert a subset of event rows into a clean, standardized evidence table."""
        case_column = event_log.get_case_column()
        activity_column = event_log.get_activity_column()
        timestamp_column = event_log.get_timestamp_column()
        lifecycle_column = event_log.get_lifecycle_column()
        resource_column = event_log.get_resource_column()

        if filtered_events_df.empty:
            return pd.DataFrame(
                columns=["case_id", "timestamp", "activity", "lifecycle", "resource"]
            )

        return pd.DataFrame({
            "case_id": filtered_events_df[case_column].astype(str),
            "timestamp": filtered_events_df[timestamp_column].astype(str),
            "activity": filtered_events_df[activity_column].astype(str),
            "lifecycle": (
                filtered_events_df[lifecycle_column].fillna("").astype(str)
                if lifecycle_column is not None
                else ""
            ),
            "resource": (
                filtered_events_df[resource_column].fillna("").astype(str)
                if resource_column is not None
                else ""
            ),
        }).reset_index(drop=True)
