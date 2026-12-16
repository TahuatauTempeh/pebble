# general-purpose analyzer for filtering an event log by start/end date or timestamp

import pandas as pd

from core.analyzers.base_analyzer import BaseCaseAnalyzer


class DateRangeAnalyzer(BaseCaseAnalyzer):
    """filters events or cases by a date/timestamp window in original or UTC timezone."""

    # constructor
    def __init__(
        self,
        start_date=None,
        end_date=None,
        filter_mode="events",
        timezone_mode="original",
        custom_title=None,
    ):
        super().__init__(custom_title=custom_title)
        start_text = str(start_date).strip() if start_date is not None else ""
        end_text = str(end_date).strip() if end_date is not None else ""
        if not start_text and not end_text:
            raise ValueError("Please provide at least a start date or an end date.")

        normalized_mode = str(filter_mode).strip().lower()
        valid_modes = ("events", "cases_with_events", "cases_starting", "cases_contained")
        if normalized_mode not in valid_modes:
            raise ValueError(
                "filter_mode must be 'events', 'cases_with_events', "
                "'cases_starting', or 'cases_contained'."
            )

        normalized_tz_mode = str(timezone_mode).strip().lower()
        if normalized_tz_mode not in ("original", "utc"):
            raise ValueError("timezone_mode must be 'original' or 'utc'.")

        # attributes
        self._start_date = start_text
        self._end_date = end_text
        self._filter_mode = normalized_mode
        self._timezone_mode = normalized_tz_mode

    # getters
    def get_start_date(self):
        return self._start_date

    def get_end_date(self):
        return self._end_date

    def get_filter_mode(self):
        return self._filter_mode

    def get_timezone_mode(self):
        return self._timezone_mode

    def get_default_title(self):
        parts = []
        if self._start_date:
            parts.append(f"from {self._start_date}")
        if self._end_date:
            parts.append(f"to {self._end_date}")
        return f"Date Filter ({self._filter_mode}, {self._timezone_mode}): {' '.join(parts)}"

    def get_rule_description(self):
        mode_labels = {
            "events": "keeps only events whose timestamp falls within the range (recomputing case durations & variants)",
            "cases_with_events": "keeps full cases that have at least one event inside the range",
            "cases_starting": "keeps full cases whose first event starts within the range",
            "cases_contained": "keeps full cases whose entire start-to-end span falls within the range",
        }
        bounds = []
        if self._start_date:
            bounds.append(f">= {self._start_date}")
        if self._end_date:
            bounds.append(f"<= {self._end_date}")
        return (
            f"Date window [{self._timezone_mode} tz] ({' and '.join(bounds)}); "
            f"{mode_labels[self._filter_mode]}."
        )

    def get_parameters(self):
        return {
            "start_date": self._start_date or None,
            "end_date": self._end_date or None,
            "filter_mode": self._filter_mode,
            "timezone_mode": self._timezone_mode,
        }

    # methods
    def run(self, event_log):
        if event_log is None:
            raise ValueError("No event log loaded.")

        try:
            sublog = event_log.create_sublog_from_date_range(
                start_date=self._start_date or None,
                end_date=self._end_date or None,
                mode=self._filter_mode,
                timezone_mode=self._timezone_mode,
            )
        except ValueError as error:
            # distinguish invalid date syntax from empty filter match
            if "Invalid date" in str(error):
                raise
            return self._build_empty_result(event_log, notes=[str(error)])

        extra_notes = []
        detected_tz = event_log.get_detected_timezones()
        if self._timezone_mode == "original" and event_log.has_local_timestamps() and detected_tz:
            extra_notes.append(
                f"Filtered using original log timezone offset(s): {', '.join(detected_tz)}."
            )
        elif self._timezone_mode == "utc":
            extra_notes.append("Filtered using normalized UTC timestamps.")

        return self._build_result_from_sublog(event_log, sublog, notes=extra_notes)

    def _find_matches(self, event_log):
        # run() is overridden so sublogs recompute durations and variants accurately
        return [], pd.DataFrame(), pd.DataFrame(), []
