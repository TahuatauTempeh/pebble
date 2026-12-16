# general-purpose analyzer for filtering events by lifecycle:transition values
# and identifying any activities that disappear after lifecycle filtering

import pandas as pd

from core.analyzers.base_analyzer import BaseCaseAnalyzer


class LifecycleFilterAnalyzer(BaseCaseAnalyzer):
    """filters event rows to selected lifecycle values and tracks disappeared activities."""

    # constructor
    def __init__(self, lifecycle_values, custom_title=None):
        super().__init__(custom_title=custom_title)
        if isinstance(lifecycle_values, str):
            raw_items = [item.strip() for item in lifecycle_values.split(",")]
        elif isinstance(lifecycle_values, (list, tuple, set)):
            raw_items = [str(item).strip() for item in lifecycle_values]
        else:
            raise ValueError("lifecycle_values must be a string or collection of strings.")

        cleaned = [item for item in raw_items if item]
        if not cleaned:
            raise ValueError("Please provide at least one lifecycle transition value.")

        # attributes
        self._lifecycle_values = cleaned
        self._normalized_targets = {item.lower() for item in cleaned}

    # getters
    def get_lifecycle_values(self):
        return list(self._lifecycle_values)

    def get_default_title(self):
        return f"Lifecycle Filter: {', '.join(self._lifecycle_values)}"

    def get_rule_description(self):
        return (
            f"Event-level filter keeping only events whose lifecycle:transition is in "
            f"{self._lifecycle_values}; tracks any activities that disappear."
        )

    def get_parameters(self):
        return {
            "lifecycle_values": list(self._lifecycle_values),
        }

    # methods
    def run(self, event_log):
        if event_log is None:
            raise ValueError("No event log loaded.")
        if not event_log.has_lifecycle():
            raise ValueError(
                "This event log does not contain a lifecycle:transition column."
            )

        dataframe = event_log.get_dataframe()
        lifecycle_col = event_log.get_lifecycle_column()
        activity_col = event_log.get_activity_column()

        normalized_col = dataframe[lifecycle_col].fillna("").astype(str).str.strip().str.lower()
        mask = normalized_col.isin(self._normalized_targets)

        original_activities = set(event_log.get_unique_activities())

        try:
            sublog = event_log.create_sublog_from_event_mask(
                event_mask=mask,
                label_suffix=self.get_title(),
            )
        except ValueError as error:
            disappeared = sorted(original_activities)
            evidence_df = self._build_disappeared_table(
                dataframe=dataframe,
                activity_col=activity_col,
                lifecycle_col=lifecycle_col,
                disappeared_activities=disappeared,
            )
            notes = [
                str(error),
                f"Disappeared activities ({len(disappeared)}): {', '.join(disappeared)}",
            ]
            empty_res = self._build_empty_result(event_log, notes=notes)
            empty_res._evidence_df = evidence_df
            return empty_res

        retained_activities = set(sublog.get_unique_activities())
        disappeared_activities = sorted(original_activities - retained_activities)
        removed_events = event_log.get_total_events() - sublog.get_total_events()

        notes = [
            f"Removed {removed_events:,} event(s) with non-matching lifecycle values.",
        ]
        if disappeared_activities:
            notes.append(
                f"Disappeared activities ({len(disappeared_activities)}): "
                f"{', '.join(disappeared_activities)}."
            )
        else:
            notes.append(
                "Disappeared activities (0): none — every original activity retained at least one matching event."
            )

        evidence_df = self._build_disappeared_table(
            dataframe=dataframe,
            activity_col=activity_col,
            lifecycle_col=lifecycle_col,
            disappeared_activities=disappeared_activities,
        )
        return self._build_result_from_sublog(
            event_log=event_log,
            sublog=sublog,
            evidence_df=evidence_df,
            notes=notes,
        )

    def _find_matches(self, event_log):
        # run() is overridden to construct a lifecycle-filtered sublog
        return [], pd.DataFrame(), pd.DataFrame(), []

    @staticmethod
    def _build_disappeared_table(dataframe, activity_col, lifecycle_col, disappeared_activities):
        if not disappeared_activities:
            return pd.DataFrame(
                columns=["activity", "status", "removed_event_count", "original_lifecycles"]
            )

        removed_subset = dataframe[dataframe[activity_col].isin(disappeared_activities)]
        rows = []
        grouped = removed_subset.groupby(activity_col, sort=True)
        for activity_name, group_df in grouped:
            lifecycles = sorted(
                group_df[lifecycle_col].fillna("").astype(str).unique().tolist()
            )
            rows.append({
                "activity": str(activity_name),
                "status": "Disappeared after lifecycle filter",
                "removed_event_count": int(len(group_df)),
                "original_lifecycles": ", ".join(lifecycles),
            })
        return pd.DataFrame(rows)
