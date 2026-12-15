# general-purpose analyzer for filtering cases by total cycle time threshold

import pandas as pd

from core.analyzers.base_analyzer import BaseCaseAnalyzer


class CaseDurationThresholdAnalyzer(BaseCaseAnalyzer):
    """selects cases whose overall cycle time satisfies a threshold in days."""

    _VALID_OPERATORS = ("<=", "<", ">=", ">")

    # constructor
    def __init__(self, threshold_operator="<=", threshold_days=3.0, custom_title=None):
        super().__init__(custom_title=custom_title)
        op_clean = str(threshold_operator).strip()
        if op_clean not in self._VALID_OPERATORS:
            raise ValueError("threshold_operator must be one of: <=, <, >=, >.")
        if threshold_days is None or str(threshold_days).strip() == "":
            raise ValueError("Please provide a numeric Threshold (days).")

        # attributes
        self._threshold_operator = op_clean
        self._threshold_days = float(threshold_days)

    # getters
    def get_threshold_operator(self):
        return self._threshold_operator

    def get_threshold_days(self):
        return self._threshold_days

    def get_default_title(self):
        return f"Case Cycle Time {self._threshold_operator} {self._threshold_days:g} days"

    def get_rule_description(self):
        return (
            f"Case total cycle time (last event - first event) "
            f"{self._threshold_operator} {self._threshold_days:g} day(s)."
        )

    def get_parameters(self):
        return {
            "threshold_operator": self._threshold_operator,
            "threshold_days": self._threshold_days,
        }

    # methods
    def _find_matches(self, event_log):
        case_df = event_log.get_case_durations_ref()
        durations = case_df["duration_days"]

        if self._threshold_operator == "<=":
            mask = durations <= self._threshold_days
        elif self._threshold_operator == "<":
            mask = durations < self._threshold_days
        elif self._threshold_operator == ">=":
            mask = durations >= self._threshold_days
        else:
            mask = durations > self._threshold_days

        matched_case_ids = case_df.loc[mask, "case_id"].tolist()
        notes = [
            f"Matched {len(matched_case_ids):,} of {len(case_df):,} case(s) with cycle time "
            f"{self._threshold_operator} {self._threshold_days:g} day(s)."
        ]
        return matched_case_ids, pd.DataFrame(), pd.DataFrame(), notes
