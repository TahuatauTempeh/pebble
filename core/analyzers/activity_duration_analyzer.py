# general-purpose analyzer for measuring elapsed duration between two activities
# (e.g. dwelling time between any Activity A and Activity B) and optionally filtering by threshold

import pandas as pd

from core.analyzers.base_analyzer import BaseCaseAnalyzer


class ActivityDurationAnalyzer(BaseCaseAnalyzer):
    """measures elapsed duration from first_activity to second_activity and filters optionally."""

    _VALID_OPERATORS = ("none", "<=", "<", ">=", ">")
    _VALID_PAIR_MODES = ("first_to_last", "first_to_first")

    # constructor
    def __init__(
        self,
        first_activity,
        second_activity,
        occurrence_mode="first_to_last",
        threshold_operator="none",
        threshold_days=None,
        lifecycle_filter="any",
        custom_title=None,
    ):
        super().__init__(custom_title=custom_title)
        first_clean = str(first_activity).strip()
        second_clean = str(second_activity).strip()
        if not first_clean or not second_clean:
            raise ValueError("Please specify both First Activity and Second Activity.")

        pair_mode = str(occurrence_mode).strip().lower()
        if pair_mode not in self._VALID_PAIR_MODES:
            raise ValueError("occurrence_mode must be 'first_to_last' or 'first_to_first'.")

        op_clean = str(threshold_operator).strip().lower() if threshold_operator else "none"
        if op_clean not in self._VALID_OPERATORS:
            raise ValueError("threshold_operator must be one of: none, <=, <, >=, >.")

        parsed_threshold = None
        if op_clean != "none":
            if threshold_days is None or str(threshold_days).strip() == "":
                raise ValueError("Please enter a numeric Threshold (days).")
            parsed_threshold = float(threshold_days)

        # attributes
        self._first_activity = first_clean
        self._second_activity = second_clean
        self._occurrence_mode = pair_mode
        self._threshold_operator = op_clean
        self._threshold_days = parsed_threshold
        self._lifecycle_filter = str(lifecycle_filter).strip() if lifecycle_filter else "any"

    # getters
    def get_first_activity(self):
        return self._first_activity

    def get_second_activity(self):
        return self._second_activity

    def get_occurrence_mode(self):
        return self._occurrence_mode

    def get_threshold_operator(self):
        return self._threshold_operator

    def get_threshold_days(self):
        return self._threshold_days

    def get_duration_metric_label(self):
        return f"{self._first_activity} -> {self._second_activity} Duration"

    def _get_duration_column(self):
        return "activity_duration_days"

    def get_default_title(self):
        base = f"Activity Duration: {self._first_activity} -> {self._second_activity}"
        if self._threshold_operator != "none":
            return f"{base} ({self._threshold_operator} {self._threshold_days:g}d)"
        return base

    def get_rule_description(self):
        pair_text = (
            "earliest occurrence of Activity A to latest occurrence of Activity B after it"
            if self._occurrence_mode == "first_to_last"
            else "earliest occurrence of Activity A to earliest occurrence of Activity B after it"
        )
        base = (
            f"Measures elapsed duration from '{self._first_activity}' to '{self._second_activity}' "
            f"({pair_text})."
        )
        if self._threshold_operator != "none":
            base += (
                f" Keeps cases where elapsed duration {self._threshold_operator} "
                f"{self._threshold_days:g} day(s)."
            )
        return base

    def get_parameters(self):
        return {
            "first_activity": self._first_activity,
            "second_activity": self._second_activity,
            "occurrence_mode": self._occurrence_mode,
            "threshold_operator": self._threshold_operator,
            "threshold_days": self._threshold_days,
            "lifecycle_filter": self._lifecycle_filter,
        }

    # methods
    def _find_matches(self, event_log):
        dataframe = event_log.get_dataframe()
        case_column = event_log.get_case_column()
        activity_column = event_log.get_activity_column()
        timestamp_column = event_log.get_timestamp_column()
        lifecycle_column = event_log.get_lifecycle_column()

        notes = []
        relevant_mask = dataframe[activity_column].isin(
            [self._first_activity, self._second_activity]
        )

        if self._lifecycle_filter.lower() != "any":
            if lifecycle_column is not None:
                lifecycle_values = (
                    dataframe[lifecycle_column].fillna("").astype(str).str.strip().str.lower()
                )
                relevant_mask = relevant_mask & (
                    lifecycle_values == self._lifecycle_filter.lower()
                )
            else:
                notes.append(
                    f"Lifecycle filter '{self._lifecycle_filter}' was requested, "
                    "but this log has no lifecycle column; matching by activity name only."
                )

        relevant_events = dataframe[relevant_mask].copy()
        if relevant_events.empty:
            notes.append(
                f"Neither '{self._first_activity}' nor '{self._second_activity}' appeared in this log."
            )
            return [], pd.DataFrame(), pd.DataFrame(), notes

        relevant_events["_global_pos"] = relevant_events.index

        first_events = relevant_events[
            relevant_events[activity_column] == self._first_activity
        ]
        second_events = relevant_events[
            relevant_events[activity_column] == self._second_activity
        ]
        if first_events.empty or second_events.empty:
            notes.append("One or both target activities did not occur in the active log.")
            return [], pd.DataFrame(), pd.DataFrame(), notes

        earliest_first = (
            first_events.groupby(case_column, sort=False)
            .first()
            .reset_index()[[case_column, "_global_pos", timestamp_column]]
            .rename(columns={
                case_column: "case_id",
                "_global_pos": "first_global_pos",
                timestamp_column: "first_timestamp",
            })
        )

        if self._occurrence_mode == "first_to_last":
            latest_second = (
                second_events.groupby(case_column, sort=False)
                .last()
                .reset_index()[[case_column, "_global_pos", timestamp_column]]
                .rename(columns={
                    case_column: "case_id",
                    "_global_pos": "second_global_pos",
                    timestamp_column: "second_timestamp",
                })
            )
            paired = earliest_first.merge(latest_second, on="case_id", how="inner")
            paired = paired[paired["first_global_pos"] < paired["second_global_pos"]].copy()
        else:
            # earliest second_activity strictly after the earliest first_activity in each case
            second_renamed = second_events[[case_column, "_global_pos", timestamp_column]].rename(
                columns={
                    case_column: "case_id",
                    "_global_pos": "second_global_pos",
                    timestamp_column: "second_timestamp",
                }
            )
            joined = earliest_first.merge(second_renamed, on="case_id", how="inner")
            after_first = joined[joined["first_global_pos"] < joined["second_global_pos"]]
            paired = (
                after_first.groupby("case_id", sort=False)
                .first()
                .reset_index()
            )

        if paired.empty:
            notes.append(
                f"No cases had '{self._first_activity}' followed by '{self._second_activity}'."
            )
            return [], pd.DataFrame(), pd.DataFrame(), notes

        elapsed_seconds = (
            paired["second_timestamp"] - paired["first_timestamp"]
        ).dt.total_seconds()
        paired["activity_duration_days"] = elapsed_seconds / 86400.0
        paired["activity_duration_hours"] = elapsed_seconds / 3600.0

        total_paired_cases = len(paired)

        if self._threshold_operator != "none":
            durations = paired["activity_duration_days"]
            if self._threshold_operator == "<=":
                paired = paired[durations <= self._threshold_days]
            elif self._threshold_operator == "<":
                paired = paired[durations < self._threshold_days]
            elif self._threshold_operator == ">=":
                paired = paired[durations >= self._threshold_days]
            elif self._threshold_operator == ">":
                paired = paired[durations > self._threshold_days]

        paired = paired.reset_index(drop=True)
        if paired.empty:
            notes.append(
                f"{total_paired_cases:,} case(s) had the pair, but 0 met threshold "
                f"{self._threshold_operator} {self._threshold_days:g} days."
            )
            return [], pd.DataFrame(), pd.DataFrame(), notes

        extra_case_df = pd.DataFrame({
            "case_id": paired["case_id"].astype(str),
            "activity_duration_days": paired["activity_duration_days"].astype(float),
            "activity_duration_hours": paired["activity_duration_hours"].astype(float),
            "first_timestamp": paired["first_timestamp"].astype(str),
            "second_timestamp": paired["second_timestamp"].astype(str),
        })

        evidence_df = pd.DataFrame({
            "case_id": paired["case_id"].astype(str),
            "first_activity": self._first_activity,
            "first_timestamp": paired["first_timestamp"].astype(str),
            "second_activity": self._second_activity,
            "second_timestamp": paired["second_timestamp"].astype(str),
            "activity_duration_days": paired["activity_duration_days"].round(4),
        })

        matched_case_ids = extra_case_df["case_id"].tolist()
        notes.append(
            f"Paired {total_paired_cases:,} case(s) with '{self._first_activity}' -> '{self._second_activity}'; "
            f"{len(matched_case_ids):,} case(s) matched final criteria."
        )
        return matched_case_ids, extra_case_df, evidence_df, notes
