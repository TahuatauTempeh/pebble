# encapsulated container for a loaded and prepared event log
# stores the dataframe, column mapping, metadata, cached case durations,
# variant summaries, and an O(1) slice index for instant case trace lookups

import os
import numpy as np
import pandas as pd


class EventLogData:
    """encapsulates a validated event log dataframe and its schema mapping."""

    # constructor
    def __init__(
        self,
        dataframe,
        file_path,
        case_column="case:concept:name",
        activity_column="concept:name",
        timestamp_column="time:timestamp",
        lifecycle_column="lifecycle:transition",
        resource_column="org:resource",
        order_column="_original_event_order",
        dropped_row_count=0,
        local_timestamp_column="_local_timestamp",
        detected_timezones=None,
    ):
        # attributes
        self._dataframe = dataframe
        self._file_path = file_path
        self._case_column = case_column
        self._activity_column = activity_column
        self._timestamp_column = timestamp_column
        self._lifecycle_column = lifecycle_column if lifecycle_column in dataframe.columns else None
        self._resource_column = resource_column if resource_column in dataframe.columns else None
        self._order_column = order_column
        self._dropped_row_count = dropped_row_count
        self._local_timestamp_column = local_timestamp_column
        self._detected_timezones = list(detected_timezones) if detected_timezones else []

        # precompute lightweight caches once on load so UI interactions stay O(1)
        self._unique_activities = self._compute_unique_values(self._activity_column)
        self._unique_lifecycles = (
            self._compute_unique_values(self._lifecycle_column)
            if self._lifecycle_column is not None
            else []
        )
        self._case_slice_index = self._build_case_slice_index()
        self._case_durations_df = self._compute_case_durations()
        self._variants_summary_df = self._compute_variant_columns()
        self._case_row_index = {
            case_id: idx
            for idx, case_id in enumerate(self._case_durations_df["case_id"].tolist())
        }
        self._cached_overview = None

    # getters
    def get_dataframe(self):
        return self._dataframe

    def get_slim_dataframe(self):
        """return only the 3 required columns (case, activity, timestamp) for fast PM4Py calls."""
        return self._dataframe[
            [self._case_column, self._activity_column, self._timestamp_column]
        ].copy()

    def get_file_path(self):
        return self._file_path

    def get_file_name(self):
        return os.path.basename(self._file_path) if self._file_path else "Untitled Log"

    def get_case_column(self):
        return self._case_column

    def get_activity_column(self):
        return self._activity_column

    def get_timestamp_column(self):
        return self._timestamp_column

    def get_lifecycle_column(self):
        return self._lifecycle_column

    def get_resource_column(self):
        return self._resource_column

    def get_order_column(self):
        return self._order_column

    def get_local_timestamp_column(self):
        return self._local_timestamp_column

    def has_local_timestamps(self):
        return (
            self._local_timestamp_column is not None
            and self._local_timestamp_column in self._dataframe.columns
        )

    def get_detected_timezones(self):
        return list(self._detected_timezones)

    def get_dropped_row_count(self):
        return self._dropped_row_count

    def has_lifecycle(self):
        return self._lifecycle_column is not None

    def has_resource(self):
        return self._resource_column is not None

    def get_available_columns(self):
        internal_columns = {self._order_column, self._local_timestamp_column}
        return [
            column_name
            for column_name in self._dataframe.columns
            if column_name not in internal_columns
        ]

    def get_total_cases(self):
        return int(len(self._case_durations_df))

    def get_total_events(self):
        return int(len(self._dataframe))

    def get_unique_activities(self):
        return list(self._unique_activities)

    def get_unique_lifecycles(self):
        return list(self._unique_lifecycles)

    def get_unique_variant_count(self):
        return int(len(self._variants_summary_df))

    def get_variants_summary_df(self):
        return self._variants_summary_df.copy()

    def get_variants_summary_ref(self):
        """return read-only reference to precomputed variants summary."""
        return self._variants_summary_df

    def get_case_durations(self):
        return self._case_durations_df.copy()

    def get_case_durations_ref(self):
        """return read-only reference to cached case durations without copying."""
        return self._case_durations_df

    def get_cached_overview(self):
        return self._cached_overview

    # setters
    def set_cached_overview(self, overview_payload):
        self._cached_overview = overview_payload

    # methods
    def get_case_slice(self, case_id):
        """return all ordered event rows for case_id in O(1) time via slice index."""
        bounds = self._case_slice_index.get(str(case_id))
        if bounds is None:
            return self._dataframe.iloc[0:0]
        start_pos, end_pos = bounds
        return self._dataframe.iloc[start_pos:end_pos]

    def get_case_summary_by_id(self, case_id):
        """return summary dict for a single case_id in O(1) time."""
        row_idx = self._case_row_index.get(str(case_id))
        if row_idx is None:
            return None

        row = self._case_durations_df.iloc[row_idx]
        return {
            "case_id": str(row["case_id"]),
            "start_time": str(row["start_time"]),
            "end_time": str(row["end_time"]),
            "duration_days": float(row["duration_days"]),
            "duration_hours": float(row["duration_seconds"]) / 3600.0,
            "event_count": int(row["event_count"]),
            "variant_name": str(row["variant_name"]),
            "variant_trace": str(row["variant_trace"]),
        }

    def get_longest_case(self):
        """return metadata dictionary for the case with maximum cycle time."""
        if self._case_durations_df.empty:
            return None
        row_idx = self._case_durations_df["duration_seconds"].idxmax()
        return self._row_to_case_dict(self._case_durations_df.loc[row_idx])

    def get_shortest_case(self):
        """return metadata dictionary for the case with minimum cycle time."""
        if self._case_durations_df.empty:
            return None
        row_idx = self._case_durations_df["duration_seconds"].idxmin()
        return self._row_to_case_dict(self._case_durations_df.loc[row_idx])

    def create_case_subset(self, max_cases):
        """return a new EventLogData containing only the first N unique cases."""
        if max_cases is None or max_cases <= 0:
            raise ValueError("max_cases must be a positive integer.")

        all_case_ids = self._case_durations_df["case_id"].tolist()
        if max_cases >= len(all_case_ids):
            return self

        return self.create_sublog_from_case_ids(
            case_ids=all_case_ids[:max_cases],
            label_suffix=f"subset: {max_cases} cases",
        )

    def create_sublog_from_case_ids(self, case_ids, label_suffix="filtered"):
        """return a new EventLogData containing only events belonging to case_ids."""
        selected_ids = set(str(case_id) for case_id in case_ids)
        if not selected_ids:
            raise ValueError("Cannot create sublog: zero cases matched the filter.")

        subset_df = self._dataframe[
            self._dataframe[self._case_column].isin(selected_ids)
        ].copy()
        subset_df = subset_df.reset_index(drop=True)

        if subset_df.empty:
            raise ValueError("Cannot create sublog: no events remain for selected cases.")

        return self._clone_with_dataframe(subset_df, label_suffix)

    def create_sublog_from_event_mask(self, event_mask, label_suffix="filtered events"):
        """return a new EventLogData containing only rows matching a boolean event mask."""
        if self._dataframe.empty:
            raise ValueError("Cannot create sublog: event log is empty.")

        subset_df = self._dataframe.loc[event_mask].copy().reset_index(drop=True)
        if subset_df.empty:
            raise ValueError("Cannot create sublog: zero events matched the filter.")

        return self._clone_with_dataframe(subset_df, label_suffix)

    def create_sublog_from_date_range(
        self,
        start_date=None,
        end_date=None,
        mode="events",
        timezone_mode="original",
    ):
        """return a new EventLogData filtered by start_date and/or end_date."""
        start_text = str(start_date).strip() if start_date is not None else ""
        end_text = str(end_date).strip() if end_date is not None else ""

        if not start_text and not end_text:
            raise ValueError("Please provide at least a start date or an end date.")

        normalized_mode = str(mode).strip().lower()
        valid_modes = ("events", "cases_with_events", "cases_starting", "cases_contained")
        if normalized_mode not in valid_modes:
            raise ValueError(
                "Date filter mode must be 'events', 'cases_with_events', "
                "'cases_starting', or 'cases_contained'."
            )

        normalized_tz_mode = str(timezone_mode).strip().lower()
        if normalized_tz_mode not in ("original", "utc"):
            raise ValueError("Timezone mode must be 'original' or 'utc'.")

        use_local = normalized_tz_mode == "original" and self.has_local_timestamps()
        target_col = self._local_timestamp_column if use_local else self._timestamp_column

        if use_local:
            start_ts = self._parse_local_timestamp(start_text, is_end=False) if start_text else None
            end_ts = self._parse_local_timestamp(end_text, is_end=True) if end_text else None
        else:
            start_ts = self._parse_utc_timestamp(start_text, is_end=False) if start_text else None
            end_ts = self._parse_utc_timestamp(end_text, is_end=True) if end_text else None

        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date cannot be later than end date.")

        if normalized_mode in ("events", "cases_with_events"):
            mask = pd.Series(True, index=self._dataframe.index)
            if start_ts is not None:
                mask = mask & (self._dataframe[target_col] >= start_ts)
            if end_ts is not None:
                mask = mask & (self._dataframe[target_col] <= end_ts)

            if normalized_mode == "events":
                filtered_df = self._dataframe.loc[mask].copy().reset_index(drop=True)
            else:
                selected_ids = set(
                    self._dataframe.loc[mask, self._case_column].astype(str).tolist()
                )
                if not selected_ids:
                    raise ValueError("No cases matched the specified date range.")
                filtered_df = self._dataframe[
                    self._dataframe[self._case_column].isin(selected_ids)
                ].copy().reset_index(drop=True)
        else:
            grouped_times = self._dataframe.groupby(self._case_column, sort=False)[target_col]
            first_times = grouped_times.first()
            last_times = grouped_times.last()
            case_mask = pd.Series(True, index=first_times.index)

            if normalized_mode == "cases_starting":
                if start_ts is not None:
                    case_mask = case_mask & (first_times >= start_ts)
                if end_ts is not None:
                    case_mask = case_mask & (first_times <= end_ts)
            else:
                if start_ts is not None:
                    case_mask = case_mask & (first_times >= start_ts)
                if end_ts is not None:
                    case_mask = case_mask & (last_times <= end_ts)

            selected_ids = set(str(cid) for cid in first_times.index[case_mask].tolist())
            if not selected_ids:
                raise ValueError("No cases matched the specified date range.")
            filtered_df = self._dataframe[
                self._dataframe[self._case_column].isin(selected_ids)
            ].copy().reset_index(drop=True)

        if filtered_df.empty:
            raise ValueError("No events matched the specified date range.")

        range_parts = []
        if start_text:
            range_parts.append(f"from {start_text}")
        if end_text:
            range_parts.append(f"to {end_text}")
        label_suffix = f"date {normalized_mode} ({normalized_tz_mode}): {' '.join(range_parts)}"
        return self._clone_with_dataframe(filtered_df, label_suffix)

    def _clone_with_dataframe(self, new_dataframe, label_suffix):
        base_path = self._file_path or "event_log.xes"
        return EventLogData(
            dataframe=new_dataframe,
            file_path=f"{base_path} [{label_suffix}]",
            case_column=self._case_column,
            activity_column=self._activity_column,
            timestamp_column=self._timestamp_column,
            lifecycle_column=self._lifecycle_column,
            resource_column=self._resource_column,
            order_column=self._order_column,
            dropped_row_count=self._dropped_row_count,
            local_timestamp_column=self._local_timestamp_column,
            detected_timezones=self._detected_timezones,
        )

    @staticmethod
    def _parse_local_timestamp(date_text, is_end=False):
        try:
            parsed = pd.to_datetime(date_text)
        except Exception as error:
            raise ValueError(f"Invalid date/timestamp '{date_text}': {error}") from error

        if pd.isna(parsed):
            raise ValueError(f"Invalid date/timestamp '{date_text}'.")

        if parsed.tzinfo is not None:
            parsed = parsed.tz_localize(None)

        is_date_only = (
            len(date_text) <= 10
            and ":" not in date_text
            and "T" not in date_text.upper()
        )
        if is_end and is_date_only:
            parsed = parsed + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
        return parsed

    @staticmethod
    def _parse_utc_timestamp(date_text, is_end=False):
        try:
            parsed = pd.to_datetime(date_text, utc=True)
        except Exception as error:
            raise ValueError(f"Invalid date/timestamp '{date_text}': {error}") from error

        if pd.isna(parsed):
            raise ValueError(f"Invalid date/timestamp '{date_text}'.")

        # if user enters a date-only value (e.g. 2021-06-30) as end_date, include the full day
        is_date_only = (
            len(date_text) <= 10
            and ":" not in date_text
            and "T" not in date_text.upper()
        )
        if is_end and is_date_only:
            parsed = parsed + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
        return parsed

    @staticmethod
    def _row_to_case_dict(row):
        return {
            "case_id": str(row["case_id"]),
            "duration_days": float(row["duration_days"]),
            "duration_seconds": float(row["duration_seconds"]),
            "event_count": int(row["event_count"]),
            "variant_name": str(row["variant_name"]),
            "variant_trace": str(row["variant_trace"]),
            "start_time": str(row["start_time"]),
            "end_time": str(row["end_time"]),
        }

    def _compute_unique_values(self, column_name):
        if self._dataframe.empty or column_name not in self._dataframe.columns:
            return []
        values = self._dataframe[column_name].dropna().astype(str)
        return sorted(values.unique().tolist())

    def _build_case_slice_index(self):
        """map each case_id to its contiguous (start_pos, end_pos) slice in O(N) once."""
        if self._dataframe.empty:
            return {}

        case_values = self._dataframe[self._case_column].to_numpy()
        total_rows = len(case_values)
        if total_rows == 0:
            return {}

        # dataframe is sorted by case_column, so boundaries mark contiguous blocks
        change_mask = np.empty(total_rows, dtype=bool)
        change_mask[0] = True
        change_mask[1:] = case_values[1:] != case_values[:-1]
        starts = np.flatnonzero(change_mask)
        ends = np.empty_like(starts)
        ends[:-1] = starts[1:]
        ends[-1] = total_rows

        slice_index = {}
        for start_pos, end_pos in zip(starts.tolist(), ends.tolist()):
            case_key = str(case_values[start_pos])
            if case_key not in slice_index:
                slice_index[case_key] = (start_pos, end_pos)
            else:
                prev_start, _prev_end = slice_index[case_key]
                slice_index[case_key] = (prev_start, end_pos)
        return slice_index

    def _compute_case_durations(self):
        """compute start time, end time, duration in days, and event count per case."""
        if self._dataframe.empty:
            return pd.DataFrame(
                columns=[
                    "case_id",
                    "start_time",
                    "end_time",
                    "duration_seconds",
                    "duration_days",
                    "event_count",
                    "variant_name",
                    "variant_trace",
                ]
            )

        grouped_cases = self._dataframe.groupby(self._case_column, sort=False)
        case_summary = grouped_cases[self._timestamp_column].agg(
            start_time="min",
            end_time="max",
            event_count="count",
        )
        case_summary = case_summary.reset_index().rename(
            columns={self._case_column: "case_id"}
        )
        case_summary["case_id"] = case_summary["case_id"].astype(str)

        duration_delta = case_summary["end_time"] - case_summary["start_time"]
        case_summary["duration_seconds"] = duration_delta.dt.total_seconds()
        case_summary["duration_days"] = case_summary["duration_seconds"] / 86400.0
        return case_summary

    def _compute_variant_columns(self):
        """compute activity trace variants per case and rank them by descending frequency."""
        if self._case_durations_df.empty:
            return pd.DataFrame(
                columns=[
                    "variant_name",
                    "case_count",
                    "case_share_pct",
                    "mean_duration_days",
                    "variant_trace",
                ]
            )

        activity_values = self._dataframe[self._activity_column].astype(str).tolist()
        case_ids = self._case_durations_df["case_id"].tolist()

        variant_traces = []
        for case_id in case_ids:
            bounds = self._case_slice_index.get(case_id)
            if bounds is None:
                variant_traces.append("")
            else:
                start_pos, end_pos = bounds
                variant_traces.append(" -> ".join(activity_values[start_pos:end_pos]))

        self._case_durations_df["variant_trace"] = variant_traces

        total_cases = len(self._case_durations_df)
        variant_stats = (
            self._case_durations_df.groupby("variant_trace", sort=False)
            .agg(
                case_count=("case_id", "count"),
                mean_duration_days=("duration_days", "mean"),
            )
            .reset_index()
            .sort_values(
                by=["case_count", "variant_trace"],
                ascending=[False, True],
            )
            .reset_index(drop=True)
        )

        variant_stats["variant_name"] = [
            f"Variant {idx + 1}" for idx in range(len(variant_stats))
        ]
        variant_stats["case_share_pct"] = (
            (variant_stats["case_count"] / total_cases) * 100.0
            if total_cases > 0
            else 0.0
        )

        trace_to_name = dict(
            zip(variant_stats["variant_trace"], variant_stats["variant_name"])
        )
        self._case_durations_df["variant_name"] = (
            self._case_durations_df["variant_trace"].map(trace_to_name)
        )

        return variant_stats[
            [
                "variant_name",
                "case_count",
                "case_share_pct",
                "mean_duration_days",
                "variant_trace",
            ]
        ].reset_index(drop=True)
