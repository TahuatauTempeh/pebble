# general-purpose analyzer for "case does NOT contain activity" queries

import pandas as pd

from core.analyzers.base_analyzer import BaseCaseAnalyzer


class NotContainsActivityAnalyzer(BaseCaseAnalyzer):
    """selects cases that do not contain any occurrence of a chosen activity."""

    # constructor
    def __init__(self, activity_name, lifecycle_filter="any", custom_title=None):
        super().__init__(custom_title=custom_title)
        # attributes
        self._activity_name = str(activity_name).strip()
        self._lifecycle_filter = str(lifecycle_filter).strip() if lifecycle_filter else "any"

    # getters
    def get_activity_name(self):
        return self._activity_name

    def get_lifecycle_filter(self):
        return self._lifecycle_filter

    def get_default_title(self):
        return f"Does Not Contain: {self._activity_name}"

    def get_rule_description(self):
        if self._lifecycle_filter.lower() == "any":
            return (
                f"Case contains ZERO events with activity '{self._activity_name}'."
            )
        return (
            f"Case contains ZERO events with activity '{self._activity_name}' "
            f"and lifecycle '{self._lifecycle_filter}'."
        )

    def get_parameters(self):
        return {
            "activity_name": self._activity_name,
            "lifecycle_filter": self._lifecycle_filter,
        }

    # methods
    def _find_matches(self, event_log):
        dataframe = event_log.get_dataframe()
        case_column = event_log.get_case_column()
        activity_column = event_log.get_activity_column()
        lifecycle_column = event_log.get_lifecycle_column()

        notes = []
        event_mask = dataframe[activity_column] == self._activity_name

        if self._lifecycle_filter.lower() != "any":
            if lifecycle_column is not None:
                lifecycle_values = (
                    dataframe[lifecycle_column].fillna("").astype(str).str.strip().str.lower()
                )
                event_mask = event_mask & (lifecycle_values == self._lifecycle_filter.lower())
            else:
                notes.append(
                    f"Lifecycle filter '{self._lifecycle_filter}' was requested, "
                    "but this log has no lifecycle column; matching by activity name only."
                )

        excluded_case_ids = set(
            dataframe.loc[event_mask, case_column].astype(str).tolist()
        )
        all_case_ids = event_log.get_case_durations_ref()["case_id"].tolist()
        matched_case_ids = [
            case_id for case_id in all_case_ids if case_id not in excluded_case_ids
        ]

        notes.append(
            f"Excluded {len(excluded_case_ids):,} case(s) containing '{self._activity_name}'; "
            f"kept {len(matched_case_ids):,} case(s)."
        )
        return matched_case_ids, pd.DataFrame(), pd.DataFrame(), notes
