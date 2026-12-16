# general-purpose analyzer for filtering events by activity name pattern

import pandas as pd

from core.analyzers.base_analyzer import BaseCaseAnalyzer


class EventActivityFilterAnalyzer(BaseCaseAnalyzer):
    """filters event rows whose activity matches a prefix, substring, suffix, or exact value."""

    _VALID_MATCH_MODES = ("prefix", "contains", "suffix", "exact")

    # constructor
    def __init__(
        self,
        match_mode="prefix",
        pattern="",
        case_sensitive=False,
        exclude_matches=False,
        custom_title=None,
    ):
        super().__init__(custom_title=custom_title)
        normalized_mode = str(match_mode).strip().lower()
        if normalized_mode not in self._VALID_MATCH_MODES:
            raise ValueError(
                f"match_mode must be one of {self._VALID_MATCH_MODES}."
            )

        clean_pattern = str(pattern).strip() if pattern is not None else ""
        if not clean_pattern:
            raise ValueError("Please provide an activity name or pattern to filter by.")

        # attributes
        self._match_mode = normalized_mode
        self._pattern = clean_pattern
        self._case_sensitive = bool(case_sensitive)
        self._exclude_matches = bool(exclude_matches)

    # getters
    def get_match_mode(self):
        return self._match_mode

    def get_pattern(self):
        return self._pattern

    def is_case_sensitive(self):
        return self._case_sensitive

    def is_exclude_matches(self):
        return self._exclude_matches

    def get_default_title(self):
        action = "Exclude" if self._exclude_matches else "Keep"
        return f"Event Filter ({action} {self._match_mode} '{self._pattern}')"

    def get_rule_description(self):
        action = "excludes" if self._exclude_matches else "keeps only"
        sensitivity = "case-sensitive" if self._case_sensitive else "case-insensitive"
        return (
            f"Event-level filter that {action} events where activity "
            f"{self._match_mode} '{self._pattern}' ({sensitivity}); "
            "recomputes case durations & variants from retained events."
        )

    def get_parameters(self):
        return {
            "match_mode": self._match_mode,
            "pattern": self._pattern,
            "case_sensitive": self._case_sensitive,
            "exclude_matches": self._exclude_matches,
        }

    # methods
    def run(self, event_log):
        if event_log is None:
            raise ValueError("No event log loaded.")

        dataframe = event_log.get_dataframe()
        activity_column = event_log.get_activity_column()
        series = dataframe[activity_column].astype(str)

        target_series = series if self._case_sensitive else series.str.lower()
        target_pattern = self._pattern if self._case_sensitive else self._pattern.lower()

        if self._match_mode == "prefix":
            mask = target_series.str.startswith(target_pattern, na=False)
        elif self._match_mode == "suffix":
            mask = target_series.str.endswith(target_pattern, na=False)
        elif self._match_mode == "contains":
            mask = target_series.str.contains(target_pattern, regex=False, na=False)
        else:
            mask = target_series == target_pattern

        if self._exclude_matches:
            mask = ~mask

        try:
            sublog = event_log.create_sublog_from_event_mask(
                event_mask=mask,
                label_suffix=self.get_title(),
            )
        except ValueError as error:
            return self._build_empty_result(event_log, notes=[str(error)])

        retained_activities = sublog.get_unique_activities()
        removed_events = event_log.get_total_events() - sublog.get_total_events()
        notes = [
            f"Filtered out {removed_events:,} event(s) from original log of "
            f"{event_log.get_total_events():,} event(s).",
            self._format_activity_summary("Retained activities", retained_activities),
        ]
        return self._build_result_from_sublog(event_log, sublog, notes=notes)

    def _find_matches(self, event_log):
        # run() is overridden to construct an event-level filtered sublog
        return [], pd.DataFrame(), pd.DataFrame(), []

    @staticmethod
    def _format_activity_summary(prefix_label, activities, limit=15):
        if not activities:
            return f"{prefix_label} (0): none"
        if len(activities) <= limit:
            return f"{prefix_label} ({len(activities)}): {', '.join(activities)}"
        shown = ", ".join(activities[:limit])
        return f"{prefix_label} ({len(activities)}): {shown}, ... (+{len(activities) - limit} more)"
