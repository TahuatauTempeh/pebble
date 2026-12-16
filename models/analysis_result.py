# encapsulated result object returned by any polymorphic case analyzer

import pandas as pd


class AnalysisResult:
    """stores the output, applied rule, metrics, and case evidence of an analysis."""

    # constructor
    def __init__(
        self,
        analysis_title,
        rule_description,
        parameters,
        matched_case_count,
        total_case_count,
        mean_cycle_time_days,
        median_cycle_time_days,
        matched_cases_df,
        evidence_df=None,
        notes=None,
        unique_variant_count=0,
        sublog_override=None,
        duration_metric_label="Cycle Time",
        matched_event_count=0,
        unique_activity_count=0,
    ):
        # attributes
        self._analysis_title = analysis_title
        self._rule_description = rule_description
        self._parameters = dict(parameters) if parameters else {}
        self._matched_case_count = int(matched_case_count)
        self._total_case_count = int(total_case_count)
        self._mean_cycle_time_days = mean_cycle_time_days
        self._median_cycle_time_days = median_cycle_time_days
        self._matched_cases_df = matched_cases_df
        self._evidence_df = evidence_df if evidence_df is not None else pd.DataFrame()
        self._notes = list(notes) if notes else []
        self._unique_variant_count = int(unique_variant_count)
        self._sublog_override = sublog_override
        self._duration_metric_label = duration_metric_label
        self._matched_event_count = int(matched_event_count)
        self._unique_activity_count = int(unique_activity_count)
        self._evidence_by_case = None

    # getters
    def get_analysis_title(self):
        return self._analysis_title

    def get_rule_description(self):
        return self._rule_description

    def get_parameters(self):
        return dict(self._parameters)

    def get_matched_case_count(self):
        return self._matched_case_count

    def get_total_case_count(self):
        return self._total_case_count

    def get_percentage(self):
        if self._total_case_count == 0:
            return 0.0
        return (self._matched_case_count / self._total_case_count) * 100.0

    def get_mean_cycle_time_days(self):
        return self._mean_cycle_time_days

    def get_median_cycle_time_days(self):
        return self._median_cycle_time_days

    def get_unique_variant_count(self):
        return self._unique_variant_count

    def get_matched_event_count(self):
        return self._matched_event_count

    def get_unique_activity_count(self):
        return self._unique_activity_count

    def get_sublog_override(self):
        return self._sublog_override

    def get_duration_metric_label(self):
        return self._duration_metric_label

    def get_matched_cases_df(self):
        return self._matched_cases_df.copy()

    def get_matched_cases_ref(self):
        """return read-only reference to matched cases without copying."""
        return self._matched_cases_df

    def get_evidence_df(self):
        return self._evidence_df.copy()

    def get_evidence_ref(self):
        """return read-only reference to evidence rows without copying."""
        return self._evidence_df

    def get_notes(self):
        return list(self._notes)

    # methods
    def get_evidence_for_case(self, case_id):
        """return evidence rows for a single case_id using a lazy O(1) index."""
        if self._evidence_df.empty or "case_id" not in self._evidence_df.columns:
            return pd.DataFrame()

        if self._evidence_by_case is None:
            grouped = self._evidence_df.groupby("case_id", sort=False).indices
            self._evidence_by_case = {
                str(key): indices for key, indices in grouped.items()
            }

        row_indices = self._evidence_by_case.get(str(case_id))
        if row_indices is None:
            return pd.DataFrame()
        return self._evidence_df.iloc[row_indices].reset_index(drop=True)

    def to_summary_dict(self):
        """flatten key metrics into a dictionary for tables and csv export."""
        mean_display = (
            round(self._mean_cycle_time_days, 4)
            if self._mean_cycle_time_days is not None
            else "N/A"
        )
        median_display = (
            round(self._median_cycle_time_days, 4)
            if self._median_cycle_time_days is not None
            else "N/A"
        )

        return {
            "Analysis": self._analysis_title,
            "Rule": self._rule_description,
            "Matched Cases": self._matched_case_count,
            "Total Cases (Denominator)": self._total_case_count,
            "Percentage (%)": round(self.get_percentage(), 4),
            "Filtered Events": self._matched_event_count,
            "Unique Activities": self._unique_activity_count,
            "Unique Variants": self._unique_variant_count,
            "Duration Metric": self._duration_metric_label,
            "Mean Duration (days)": mean_display,
            "Median Duration (days)": median_display,
        }
