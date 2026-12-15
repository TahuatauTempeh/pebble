# general-purpose analyzer for filtering an event log by start/end date or timestamp

import pandas as pd

from core.analyzers.base_analyzer import BaseCaseAnalyzer
from models.analysis_result import AnalysisResult


class DateRangeAnalyzer(BaseCaseAnalyzer):
    """filters events or cases by a UTC date/timestamp window."""

    # constructor
    def __init__(
        self,
        start_date=None,
        end_date=None,
        filter_mode="events",
        custom_title=None,
    ):
        super().__init__(custom_title=custom_title)
        start_text = str(start_date).strip() if start_date is not None else ""
        end_text = str(end_date).strip() if end_date is not None else ""
        if not start_text and not end_text:
            raise ValueError("Please provide at least a start date or an end date.")

        normalized_mode = str(filter_mode).strip().lower()
        if normalized_mode not in ("events", "cases_starting", "cases_contained"):
            raise ValueError(
                "filter_mode must be 'events', 'cases_starting', or 'cases_contained'."
            )

        # attributes
        self._start_date = start_text
        self._end_date = end_text
        self._filter_mode = normalized_mode

    # getters
    def get_start_date(self):
        return self._start_date

    def get_end_date(self):
        return self._end_date

    def get_filter_mode(self):
        return self._filter_mode

    def get_default_title(self):
        parts = []
        if self._start_date:
            parts.append(f"from {self._start_date}")
        if self._end_date:
            parts.append(f"to {self._end_date}")
        return f"Date Filter ({self._filter_mode}): {' '.join(parts)}"

    def get_rule_description(self):
        mode_labels = {
            "events": "keeps only events whose timestamp falls within the range (recomputing case durations & variants)",
            "cases_starting": "keeps full cases whose first event starts within the range",
            "cases_contained": "keeps full cases whose entire start-to-end span falls within the range",
        }
        bounds = []
        if self._start_date:
            bounds.append(f">= {self._start_date}")
        if self._end_date:
            bounds.append(f"<= {self._end_date}")
        return f"Date window ({' and '.join(bounds)}); {mode_labels[self._filter_mode]}."

    def get_parameters(self):
        return {
            "start_date": self._start_date or None,
            "end_date": self._end_date or None,
            "filter_mode": self._filter_mode,
        }

    # methods
    def run(self, event_log):
        if event_log is None:
            raise ValueError("No event log loaded.")

        total_case_count = event_log.get_total_cases()
        try:
            sublog = event_log.create_sublog_from_date_range(
                start_date=self._start_date or None,
                end_date=self._end_date or None,
                mode=self._filter_mode,
            )
        except ValueError as error:
            # distinguish invalid date syntax from empty filter match
            if "Invalid date" in str(error):
                raise
            return AnalysisResult(
                analysis_title=self.get_title(),
                rule_description=self.get_rule_description(),
                parameters=self.get_parameters(),
                matched_case_count=0,
                total_case_count=total_case_count,
                mean_cycle_time_days=None,
                median_cycle_time_days=None,
                matched_cases_df=pd.DataFrame(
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
                ),
                evidence_df=pd.DataFrame(),
                notes=[str(error)],
                unique_variant_count=0,
                sublog_override=None,
            )

        matched_cases_df = sublog.get_case_durations()
        matched_case_count = len(matched_cases_df)
        mean_cycle = float(matched_cases_df["duration_days"].mean()) if matched_case_count > 0 else None
        median_cycle = float(matched_cases_df["duration_days"].median()) if matched_case_count > 0 else None
        unique_variants = sublog.get_unique_variant_count()

        notes = [
            f"Retained {sublog.get_total_cases():,} case(s) and "
            f"{sublog.get_total_events():,} event(s) across {unique_variants:,} unique variant(s)."
        ]

        return AnalysisResult(
            analysis_title=self.get_title(),
            rule_description=self.get_rule_description(),
            parameters=self.get_parameters(),
            matched_case_count=matched_case_count,
            total_case_count=total_case_count,
            mean_cycle_time_days=mean_cycle,
            median_cycle_time_days=median_cycle,
            matched_cases_df=matched_cases_df,
            evidence_df=pd.DataFrame(),
            notes=notes,
            unique_variant_count=unique_variants,
            sublog_override=sublog,
        )

    def _find_matches(self, event_log):
        # run() is overridden so event-trimmed sublogs recompute durations and variants accurately
        return [], pd.DataFrame(), pd.DataFrame(), []
