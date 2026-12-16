# general-purpose analyzer for trace endpoint queries (first, last, or both events)

import pandas as pd

from core.analyzers.base_analyzer import BaseCaseAnalyzer


class EndpointActivityAnalyzer(BaseCaseAnalyzer):
    """selects cases whose first, last, or both endpoint events match chosen activities."""

    # constructor
    def __init__(
        self,
        activity_name="",
        position="last",
        start_activity=None,
        end_activity=None,
        custom_title=None,
    ):
        super().__init__(custom_title=custom_title)
        normalized_position = str(position).strip().lower()
        if normalized_position not in ("first", "last", "both"):
            raise ValueError("position must be 'first', 'last', or 'both'.")

        primary_name = str(activity_name).strip() if activity_name else ""
        start_name = str(start_activity).strip() if start_activity else ""
        end_name = str(end_activity).strip() if end_activity else ""

        if normalized_position == "first":
            start_name = start_name or primary_name
            if not start_name:
                raise ValueError("Please specify the start activity.")
        elif normalized_position == "last":
            end_name = end_name or primary_name
            if not end_name:
                raise ValueError("Please specify the end activity.")
        else:
            start_name = start_name or primary_name
            if not start_name or not end_name:
                raise ValueError("Please specify both start activity and end activity.")

        # attributes
        self._position = normalized_position
        self._start_activity = start_name
        self._end_activity = end_name
        self._activity_name = start_name if normalized_position == "first" else end_name

    # getters
    def get_activity_name(self):
        return self._activity_name

    def get_start_activity(self):
        return self._start_activity

    def get_end_activity(self):
        return self._end_activity

    def get_position(self):
        return self._position

    def get_default_title(self):
        if self._position == "both":
            return f"Starts '{self._start_activity}' & Ends '{self._end_activity}'"
        position_label = "Ends With" if self._position == "last" else "Starts With"
        return f"{position_label} Activity: {self._activity_name}"

    def get_rule_description(self):
        if self._position == "both":
            return (
                f"The FIRST event has activity '{self._start_activity}' AND the LAST event "
                f"in the ordered case trace has activity '{self._end_activity}'."
            )
        position_word = "LAST" if self._position == "last" else "FIRST"
        return (
            f"The {position_word} event in the ordered case trace has activity "
            f"'{self._activity_name}'."
        )

    def get_parameters(self):
        if self._position == "both":
            return {
                "position": self._position,
                "start_activity": self._start_activity,
                "end_activity": self._end_activity,
            }
        return {
            "activity_name": self._activity_name,
            "position": self._position,
        }

    # methods
    def _find_matches(self, event_log):
        dataframe = event_log.get_dataframe()
        case_column = event_log.get_case_column()
        activity_column = event_log.get_activity_column()
        timestamp_column = event_log.get_timestamp_column()

        grouped_cases = dataframe.groupby(case_column, sort=False)

        if self._position == "both":
            return self._find_both_endpoints(
                event_log,
                grouped_cases,
                case_column,
                activity_column,
                timestamp_column,
            )

        endpoint_events = (
            grouped_cases.tail(1)
            if self._position == "last"
            else grouped_cases.head(1)
        )

        matched_endpoints = endpoint_events[
            endpoint_events[activity_column] == self._activity_name
        ]

        notes = []
        if matched_endpoints.empty:
            notes.append(
                f"No cases have '{self._activity_name}' as their {self._position} event."
            )
            return [], pd.DataFrame(), pd.DataFrame(), notes

        extra_case_df = pd.DataFrame({
            "case_id": matched_endpoints[case_column].astype(str),
            "endpoint_activity": matched_endpoints[activity_column].astype(str),
            "endpoint_timestamp": matched_endpoints[timestamp_column].astype(str),
        }).reset_index(drop=True)

        matched_case_ids = extra_case_df["case_id"].tolist()
        evidence_df = self._build_event_evidence_table(event_log, matched_endpoints)
        notes.append(
            f"Checked the {self._position} event of all {event_log.get_total_cases():,} ordered traces."
        )
        return matched_case_ids, extra_case_df, evidence_df, notes

    def _find_both_endpoints(
        self,
        event_log,
        grouped_cases,
        case_column,
        activity_column,
        timestamp_column,
    ):
        first_events = grouped_cases.head(1).copy()
        last_events = grouped_cases.tail(1).copy()

        first_lookup = first_events.set_index(first_events[case_column].astype(str))
        last_lookup = last_events.set_index(last_events[case_column].astype(str))

        matching_start_ids = set(
            first_lookup.index[first_lookup[activity_column] == self._start_activity]
        )
        matching_end_ids = set(
            last_lookup.index[last_lookup[activity_column] == self._end_activity]
        )
        matched_ids_set = matching_start_ids & matching_end_ids

        notes = []
        if not matched_ids_set:
            notes.append(
                f"No cases start with '{self._start_activity}' and end with '{self._end_activity}'."
            )
            return [], pd.DataFrame(), pd.DataFrame(), notes

        # preserve original trace ordering from first_lookup
        ordered_ids = [cid for cid in first_lookup.index if cid in matched_ids_set]
        extra_case_df = pd.DataFrame({
            "case_id": ordered_ids,
            "start_activity": [self._start_activity] * len(ordered_ids),
            "end_activity": [self._end_activity] * len(ordered_ids),
            "start_timestamp": [str(first_lookup.at[cid, timestamp_column]) for cid in ordered_ids],
            "end_timestamp": [str(last_lookup.at[cid, timestamp_column]) for cid in ordered_ids],
        })

        matched_first_rows = first_events[first_events[case_column].astype(str).isin(matched_ids_set)]
        matched_last_rows = last_events[last_events[case_column].astype(str).isin(matched_ids_set)]
        combined_endpoints = pd.concat([matched_first_rows, matched_last_rows]).sort_index()
        combined_endpoints = combined_endpoints[~combined_endpoints.index.duplicated(keep="first")]

        evidence_df = self._build_event_evidence_table(event_log, combined_endpoints)
        notes.append(
            f"Checked start ('{self._start_activity}') and end ('{self._end_activity}') "
            f"events across {event_log.get_total_cases():,} ordered traces."
        )
        return ordered_ids, extra_case_df, evidence_df, notes
