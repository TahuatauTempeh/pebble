# general-purpose analyzer for filtering by any numeric or categorical log attribute

import pandas as pd

from core.analyzers.base_analyzer import BaseCaseAnalyzer


class AttributeFilterAnalyzer(BaseCaseAnalyzer):
    """filters cases or events using a numeric range, exact match, or substring on any column."""

    _VALID_MATCH_MODES = ("numeric_range", "equals", "contains")
    _VALID_SCOPES = ("case", "event")

    # constructor
    def __init__(
        self,
        attribute_name,
        match_mode="numeric_range",
        min_value=None,
        max_value=None,
        expected_value="",
        scope="case",
        case_sensitive=False,
        custom_title=None,
    ):
        super().__init__(custom_title=custom_title)
        attr_text = str(attribute_name).strip() if attribute_name is not None else ""
        if not attr_text:
            raise ValueError("Please select an attribute column to filter on.")

        normalized_mode = str(match_mode).strip().lower()
        if normalized_mode not in self._VALID_MATCH_MODES:
            raise ValueError(f"match_mode must be one of {self._VALID_MATCH_MODES}.")

        normalized_scope = str(scope).strip().lower()
        if normalized_scope not in self._VALID_SCOPES:
            raise ValueError(f"scope must be one of {self._VALID_SCOPES}.")

        parsed_min = None
        parsed_max = None
        clean_expected = str(expected_value).strip() if expected_value is not None else ""

        if normalized_mode == "numeric_range":
            min_text = str(min_value).strip() if min_value is not None else ""
            max_text = str(max_value).strip() if max_value is not None else ""
            if not min_text and not max_text:
                raise ValueError(
                    "Please enter at least a Min value or a Max value for a numeric range."
                )
            if min_text:
                try:
                    parsed_min = float(min_text)
                except ValueError as error:
                    raise ValueError(f"Invalid numeric Min value '{min_text}'.") from error
            if max_text:
                try:
                    parsed_max = float(max_text)
                except ValueError as error:
                    raise ValueError(f"Invalid numeric Max value '{max_text}'.") from error
            if parsed_min is not None and parsed_max is not None and parsed_min > parsed_max:
                raise ValueError("Min value cannot be greater than Max value.")
        elif not clean_expected:
            raise ValueError("Please enter a value to match for this attribute filter.")

        # attributes
        self._attribute_name = attr_text
        self._match_mode = normalized_mode
        self._min_value = parsed_min
        self._max_value = parsed_max
        self._expected_value = clean_expected
        self._scope = normalized_scope
        self._case_sensitive = bool(case_sensitive)

    # getters
    def get_attribute_name(self):
        return self._attribute_name

    def get_match_mode(self):
        return self._match_mode

    def get_min_value(self):
        return self._min_value

    def get_max_value(self):
        return self._max_value

    def get_expected_value(self):
        return self._expected_value

    def get_scope(self):
        return self._scope

    def get_default_title(self):
        if self._match_mode == "numeric_range":
            bounds = self._format_range_text()
            return f"Attribute ({self._attribute_name} {bounds}, {self._scope})"
        return f"Attribute ({self._attribute_name} {self._match_mode} '{self._expected_value}', {self._scope})"

    def get_rule_description(self):
        if self._match_mode == "numeric_range":
            condition = f"has numeric value {self._format_range_text()} (inclusive)"
        elif self._match_mode == "equals":
            condition = f"equals '{self._expected_value}'"
        else:
            condition = f"contains '{self._expected_value}'"

        scope_desc = (
            "keeps full cases with at least one matching event"
            if self._scope == "case"
            else "keeps only matching event rows"
        )
        return f"Attribute '{self._attribute_name}' {condition}; {scope_desc}."

    def get_parameters(self):
        return {
            "attribute_name": self._attribute_name,
            "match_mode": self._match_mode,
            "min_value": self._min_value,
            "max_value": self._max_value,
            "expected_value": self._expected_value,
            "scope": self._scope,
            "case_sensitive": self._case_sensitive,
        }

    # methods
    def run(self, event_log):
        if event_log is None:
            raise ValueError("No event log loaded.")
        dataframe = event_log.get_dataframe()
        if self._attribute_name not in dataframe.columns:
            raise ValueError(
                f"Attribute '{self._attribute_name}' does not exist in the loaded log."
            )

        if self._scope == "case":
            return super().run(event_log)

        mask = self._build_event_mask(dataframe)
        try:
            sublog = event_log.create_sublog_from_event_mask(
                event_mask=mask,
                label_suffix=self.get_title(),
            )
        except ValueError as error:
            return self._build_empty_result(event_log, notes=[str(error)])

        notes = [
            f"Filtered event rows using attribute '{self._attribute_name}'."
        ]
        return self._build_result_from_sublog(event_log, sublog, notes=notes)

    def _find_matches(self, event_log):
        dataframe = event_log.get_dataframe()
        case_column = event_log.get_case_column()
        mask = self._build_event_mask(dataframe)
        matched_rows = dataframe.loc[mask]

        notes = []
        if matched_rows.empty:
            notes.append(
                f"No cases matched attribute rule on '{self._attribute_name}'."
            )
            return [], pd.DataFrame(), pd.DataFrame(), notes

        first_per_case = matched_rows.groupby(case_column, sort=False).first().reset_index()
        extra_case_df = pd.DataFrame({
            "case_id": first_per_case[case_column].astype(str),
            "attribute_value": first_per_case[self._attribute_name].astype(str),
        })
        matched_case_ids = extra_case_df["case_id"].tolist()
        evidence_df = self._build_event_evidence_table(event_log, matched_rows)
        notes.append(
            f"Evaluated '{self._attribute_name}' across all {event_log.get_total_cases():,} cases."
        )
        return matched_case_ids, extra_case_df, evidence_df, notes

    def _build_event_mask(self, dataframe):
        raw_series = dataframe[self._attribute_name]
        if self._match_mode == "numeric_range":
            numeric_series = pd.to_numeric(raw_series, errors="coerce")
            mask = numeric_series.notna()
            if self._min_value is not None:
                mask = mask & (numeric_series >= self._min_value)
            if self._max_value is not None:
                mask = mask & (numeric_series <= self._max_value)
            return mask

        text_series = raw_series.dropna().astype(str).reindex(dataframe.index, fill_value="")
        non_null_mask = raw_series.notna()
        target_series = text_series if self._case_sensitive else text_series.str.lower()
        target_value = self._expected_value if self._case_sensitive else self._expected_value.lower()

        if self._match_mode == "equals":
            return non_null_mask & (target_series == target_value)
        return non_null_mask & target_series.str.contains(target_value, regex=False, na=False)

    def _format_range_text(self):
        if self._min_value is not None and self._max_value is not None:
            return f"in [{self._min_value:g}, {self._max_value:g}]"
        if self._min_value is not None:
            return f">= {self._min_value:g}"
        return f"<= {self._max_value:g}"
