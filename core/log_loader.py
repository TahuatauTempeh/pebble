# handles reading, validating, and sorting xes event logs using pm4py
# supports both plain .xes files and gzip-compressed .xes.gz files

import gzip
import os
import re
import shutil
import tempfile

import pandas as pd

from models.event_log_data import EventLogData

_XES_TIMESTAMP_PATTERN = re.compile(
    r'<date\b[^>]*?(?:'
    r'key\s*=\s*["\']time:timestamp["\'][^>]*?value\s*=\s*["\']([^"\']+)["\']'
    r'|'
    r'value\s*=\s*["\']([^"\']+)["\'][^>]*?key\s*=\s*["\']time:timestamp["\']'
    r')'
)
_TZ_SUFFIX_PATTERN = re.compile(r"(Z|[+-]\d{2}:?\d{2})$")


class EventLogLoader:
    """loads any valid xes or gzipped xes file into an EventLogData object."""

    # constructor
    def __init__(
        self,
        case_column="case:concept:name",
        activity_column="concept:name",
        timestamp_column="time:timestamp",
        lifecycle_column="lifecycle:transition",
        resource_column="org:resource",
    ):
        # attributes
        self._case_column = case_column
        self._activity_column = activity_column
        self._timestamp_column = timestamp_column
        self._lifecycle_column = lifecycle_column
        self._resource_column = resource_column
        self._order_column = "_original_event_order"
        self._local_timestamp_column = "_local_timestamp"

    # getters
    def get_required_columns(self):
        return [
            self._case_column,
            self._activity_column,
            self._timestamp_column,
        ]

    # methods
    def load_from_file(self, file_path, status_callback=None):
        """read, validate, and sort an xes event log into an EventLogData object."""
        if not file_path or not os.path.exists(file_path):
            raise FileNotFoundError(f"Event log file not found: {file_path}")

        is_gzip_file = self._is_gzip_file(file_path)
        if not is_gzip_file and not file_path.lower().endswith(".xes"):
            raise ValueError(
                "Unsupported file format. Please select a .xes or .xes.gz file."
            )

        raw_dataframe = self._read_xes_with_pm4py(
            file_path=file_path,
            is_gzip_file=is_gzip_file,
            status_callback=status_callback,
        )

        return self.prepare_dataframe(
            raw_dataframe=raw_dataframe,
            file_path=file_path,
            status_callback=status_callback,
        )

    def prepare_dataframe(self, raw_dataframe, file_path="in_memory.xes", status_callback=None):
        """validate columns, parse timestamps, and stably sort events per case."""
        self._validate_columns(raw_dataframe)

        prepared_df = raw_dataframe.copy()
        if self._order_column not in prepared_df.columns:
            prepared_df[self._order_column] = range(len(prepared_df))

        self._report_status(status_callback, "Parsing timestamps and sorting traces...")

        raw_local_series = (
            prepared_df[self._local_timestamp_column]
            if self._local_timestamp_column in prepared_df.columns
            else prepared_df[self._timestamp_column]
        )
        local_timestamps, detected_timezones = self._parse_local_timestamps(raw_local_series)

        # ensure case id and activity are clean strings (while preserving true missing values)
        prepared_df[self._timestamp_column] = pd.to_datetime(
            prepared_df[self._timestamp_column],
            utc=True,
            errors="coerce",
        )
        prepared_df[self._local_timestamp_column] = local_timestamps.where(
            local_timestamps.notna(),
            prepared_df[self._timestamp_column].dt.tz_localize(None),
        )

        row_count_before = len(prepared_df)
        prepared_df = prepared_df.dropna(
            subset=[self._case_column, self._timestamp_column]
        )
        dropped_row_count = row_count_before - len(prepared_df)

        if dropped_row_count > 0:
            self._report_status(
                status_callback,
                f"Dropped {dropped_row_count:,} row(s) missing case ID or valid timestamp.",
            )

        prepared_df[self._case_column] = prepared_df[self._case_column].astype(str)
        prepared_df[self._activity_column] = prepared_df[self._activity_column].astype(str)

        # mergesort keeps the original file order whenever two events share a timestamp
        prepared_df = prepared_df.sort_values(
            by=[self._case_column, self._timestamp_column, self._order_column],
            kind="mergesort",
        )
        prepared_df = prepared_df.reset_index(drop=True)

        self._report_status(status_callback, "Computing case durations and metadata...")
        event_log = EventLogData(
            dataframe=prepared_df,
            file_path=file_path,
            case_column=self._case_column,
            activity_column=self._activity_column,
            timestamp_column=self._timestamp_column,
            lifecycle_column=self._lifecycle_column,
            resource_column=self._resource_column,
            order_column=self._order_column,
            dropped_row_count=dropped_row_count,
            local_timestamp_column=self._local_timestamp_column,
            detected_timezones=detected_timezones,
        )

        self._report_status(
            status_callback,
            f"Loaded {event_log.get_total_cases():,} cases and {event_log.get_total_events():,} events.",
        )
        return event_log

    def remap_log(
        self,
        event_log,
        case_column,
        activity_column,
        timestamp_column,
        lifecycle_column=None,
        resource_column=None,
        status_callback=None,
    ):
        """rebuild an EventLogData using custom column mappings from the loaded dataframe."""
        if event_log is None:
            raise ValueError("No event log loaded to remap.")

        source_df = event_log.get_dataframe()
        for label, col_name in (
            ("Case ID", case_column),
            ("Activity", activity_column),
            ("Timestamp", timestamp_column),
        ):
            if not col_name or col_name not in source_df.columns:
                raise ValueError(f"Selected {label} column '{col_name}' does not exist in the log.")

        cleaned_lifecycle = lifecycle_column if lifecycle_column and lifecycle_column != "(none)" else None
        cleaned_resource = resource_column if resource_column and resource_column != "(none)" else None

        if cleaned_lifecycle is not None and cleaned_lifecycle not in source_df.columns:
            raise ValueError(f"Selected Lifecycle column '{cleaned_lifecycle}' does not exist.")
        if cleaned_resource is not None and cleaned_resource not in source_df.columns:
            raise ValueError(f"Selected Resource column '{cleaned_resource}' does not exist.")

        copy_df = source_df.copy()
        if (
            timestamp_column != event_log.get_timestamp_column()
            and self._local_timestamp_column in copy_df.columns
        ):
            copy_df = copy_df.drop(columns=[self._local_timestamp_column])

        remapped_loader = EventLogLoader(
            case_column=case_column,
            activity_column=activity_column,
            timestamp_column=timestamp_column,
            lifecycle_column=cleaned_lifecycle or "__none_lifecycle__",
            resource_column=cleaned_resource or "__none_resource__",
        )
        return remapped_loader.prepare_dataframe(
            raw_dataframe=copy_df,
            file_path=event_log.get_file_path(),
            status_callback=status_callback,
        )

    def _read_xes_with_pm4py(self, file_path, is_gzip_file, status_callback):
        """unpack gzip if needed and parse the xes file through pm4py."""
        import pm4py

        temp_xes_path = None
        target_path = file_path
        raw_timestamps = None

        try:
            if is_gzip_file:
                self._report_status(status_callback, "Decompressing gzip event log...")
                file_descriptor, temp_xes_path = tempfile.mkstemp(suffix=".xes")
                os.close(file_descriptor)
                with gzip.open(file_path, "rb") as source_file:
                    with open(temp_xes_path, "wb") as output_file:
                        shutil.copyfileobj(source_file, output_file)
                target_path = temp_xes_path

            self._report_status(status_callback, "Reading XES event log with PM4Py...")
            try:
                loaded_log = pm4py.read_xes(target_path)
            except Exception as error:
                raise ValueError(f"PM4Py failed to parse the XES file: {error}") from error

            raw_timestamps = self._extract_raw_xes_timestamps(target_path)
        finally:
            if temp_xes_path is not None and os.path.exists(temp_xes_path):
                os.remove(temp_xes_path)

        raw_dataframe = pd.DataFrame(loaded_log)
        raw_dataframe[self._order_column] = range(len(raw_dataframe))
        if raw_timestamps is not None and len(raw_timestamps) == len(raw_dataframe):
            raw_dataframe[self._local_timestamp_column] = raw_timestamps
        return raw_dataframe

    def _extract_raw_xes_timestamps(self, xes_path):
        """extract raw xml timestamp strings before pm4py normalizes offsets to utc."""
        raw_timestamps = []
        try:
            with open(xes_path, "r", encoding="utf-8", errors="ignore") as xes_file:
                for line in xes_file:
                    for match in _XES_TIMESTAMP_PATTERN.finditer(line):
                        value = match.group(1) if match.group(1) is not None else match.group(2)
                        raw_timestamps.append(value)
        except OSError:
            return None
        return raw_timestamps

    def _parse_local_timestamps(self, raw_series):
        """parse naive wall-clock timestamps and collect unique timezone offsets."""
        if pd.api.types.is_datetime64_any_dtype(raw_series):
            tz = getattr(raw_series.dt, "tz", None)
            detected = [str(tz)] if tz is not None else []
            naive = raw_series.dt.tz_localize(None)
            return naive, detected

        as_text = raw_series.dropna().astype(str)
        if as_text.empty:
            return pd.Series(pd.NaT, index=raw_series.index), []

        detected_timezones = (
            as_text.str.extract(_TZ_SUFFIX_PATTERN, expand=False)
            .dropna()
            .unique()
            .tolist()
        )
        stripped_text = raw_series.astype(str).str.replace(
            _TZ_SUFFIX_PATTERN,
            "",
            regex=True,
        )
        try:
            naive_timestamps = pd.to_datetime(
                stripped_text,
                format="ISO8601",
                errors="coerce",
            )
        except (ValueError, TypeError):
            naive_timestamps = pd.to_datetime(stripped_text, errors="coerce")

        return naive_timestamps, detected_timezones

    def _validate_columns(self, dataframe):
        """ensure required event log attributes exist in the dataframe."""
        if dataframe.empty:
            raise ValueError("The loaded event log contains zero events.")

        missing_columns = [
            column_name
            for column_name in self.get_required_columns()
            if column_name not in dataframe.columns
        ]
        if missing_columns:
            available_columns = list(dataframe.columns)
            raise ValueError(
                f"Required attribute(s) missing: {missing_columns}. "
                f"Available attributes: {available_columns}"
            )

    @staticmethod
    def _is_gzip_file(file_path):
        """inspect the first two bytes to detect gzip compression regardless of filename."""
        with open(file_path, "rb") as binary_file:
            return binary_file.read(2) == b"\x1f\x8b"

    @staticmethod
    def _report_status(status_callback, message):
        if status_callback is not None:
            status_callback(message)
