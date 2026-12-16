# factory that builds general-purpose case analyzers and optional exercise presets
# using the exact same polymorphic analyzer hierarchy

from core.analyzers.activity_duration_analyzer import ActivityDurationAnalyzer
from core.analyzers.all_cases_analyzer import AllCasesAnalyzer
from core.analyzers.attribute_filter_analyzer import AttributeFilterAnalyzer
from core.analyzers.case_duration_threshold_analyzer import CaseDurationThresholdAnalyzer
from core.analyzers.contains_activity_analyzer import ContainsActivityAnalyzer
from core.analyzers.date_range_analyzer import DateRangeAnalyzer
from core.analyzers.endpoint_activity_analyzer import EndpointActivityAnalyzer
from core.analyzers.eventually_follows_analyzer import EventuallyFollowsAnalyzer
from core.analyzers.event_activity_filter_analyzer import EventActivityFilterAnalyzer
from core.analyzers.lifecycle_filter_analyzer import LifecycleFilterAnalyzer
from core.analyzers.not_contains_activity_analyzer import NotContainsActivityAnalyzer
from core.analyzers.repeated_activity_analyzer import RepeatedActivityAnalyzer
from core.analyzers.same_resource_analyzer import SameResourceAnalyzer
from core.analyzers.top_variants_analyzer import TopVariantsAnalyzer


class AnalysisPresetFactory:
    """creates reusable analyzer configurations and optional FBPM Chapter 11 presets."""

    # methods
    @staticmethod
    def get_fbpm_chapter11_presets():
        """return preset metadata dicts used to populate general query controls."""
        return [
            {
                "code": "11.7 A & B",
                "label": "11.7 A & B — All Cases & Mean Cycle Time",
                "rule_type": "all_cases",
                "activity_a": "",
                "activity_b": "",
                "position": "last",
                "min_occurrences": 2,
                "lifecycle": "any",
            },
            {
                "code": "11.7 C",
                "label": "11.7 C — Successful Cases (Contains O_Accepted)",
                "rule_type": "contains",
                "activity_a": "O_Accepted",
                "activity_b": "",
                "position": "last",
                "min_occurrences": 2,
                "lifecycle": "any",
            },
            {
                "code": "11.7 D",
                "label": "11.7 D — Unsuccessful Cases (Contains O_Refused)",
                "rule_type": "contains",
                "activity_a": "O_Refused",
                "activity_b": "",
                "position": "last",
                "min_occurrences": 2,
                "lifecycle": "any",
            },
            {
                "code": "11.7 E",
                "label": "11.7 E — Canceled Cases (Ends With O_Cancelled)",
                "rule_type": "endpoint",
                "activity_a": "O_Cancelled",
                "activity_b": "",
                "position": "last",
                "min_occurrences": 2,
                "lifecycle": "any",
            },
            {
                "code": "11.15",
                "label": "11.15 — W_Assess Potential Fraud Completed >= 2x",
                "rule_type": "repeated",
                "activity_a": "W_Assess potential fraud",
                "activity_b": "",
                "position": "last",
                "min_occurrences": 2,
                "lifecycle": "complete",
            },
            {
                "code": "11.18",
                "label": "11.18 — W_Assess Potential Fraud Completed >= 2x (Same Resource)",
                "rule_type": "same_resource",
                "activity_a": "W_Assess potential fraud",
                "activity_b": "",
                "position": "last",
                "min_occurrences": 2,
                "lifecycle": "complete",
            },
            {
                "code": "11.22",
                "label": "11.22 — O_Cancelled Eventually Followed By O_Accepted",
                "rule_type": "eventually_follows",
                "activity_a": "O_Cancelled",
                "activity_b": "O_Accepted",
                "position": "last",
                "min_occurrences": 2,
                "lifecycle": "any",
            },
        ]

    @staticmethod
    def resolve_activity_name(requested_name, available_activities):
        """match activity name case-insensitively against the loaded log if possible."""
        if not requested_name:
            return ""
        if requested_name in available_activities:
            return requested_name

        lookup = {name.lower(): name for name in available_activities}
        return lookup.get(requested_name.lower(), requested_name)

    @classmethod
    def build_analyzer(
        cls,
        rule_type,
        activity_a="",
        activity_b="",
        position="last",
        min_occurrences=2,
        lifecycle="any",
        start_date=None,
        end_date=None,
        date_mode="events",
        timezone_mode="original",
        occurrence_mode="first_to_last",
        threshold_operator="none",
        threshold_days=None,
        match_mode="prefix",
        pattern="",
        case_sensitive=False,
        exclude_matches=False,
        lifecycle_values="",
        attribute_name="",
        attr_match_mode="numeric_range",
        min_value=None,
        max_value=None,
        expected_value="",
        attr_scope="case",
        top_k=5,
        custom_title=None,
    ):
        """instantiate the appropriate BaseCaseAnalyzer subclass polymorphically."""
        if rule_type == "all_cases":
            return AllCasesAnalyzer(custom_title=custom_title)

        if rule_type == "contains":
            if not activity_a:
                raise ValueError("Please select an activity for the Contains rule.")
            return ContainsActivityAnalyzer(
                activity_name=activity_a,
                lifecycle_filter=lifecycle,
                custom_title=custom_title,
            )

        if rule_type == "not_contains":
            if not activity_a:
                raise ValueError("Please select an activity for the Does Not Contain rule.")
            return NotContainsActivityAnalyzer(
                activity_name=activity_a,
                lifecycle_filter=lifecycle,
                custom_title=custom_title,
            )

        if rule_type == "endpoint":
            if position == "both":
                if not activity_a or not activity_b:
                    raise ValueError(
                        "Please select both Start Activity and End Activity for the Endpoint rule."
                    )
                return EndpointActivityAnalyzer(
                    position="both",
                    start_activity=activity_a,
                    end_activity=activity_b,
                    custom_title=custom_title,
                )
            if not activity_a:
                raise ValueError("Please select an activity for the Endpoint rule.")
            return EndpointActivityAnalyzer(
                activity_name=activity_a,
                position=position,
                custom_title=custom_title,
            )

        if rule_type == "repeated":
            if not activity_a:
                raise ValueError("Please select an activity for the Repeated Activity rule.")
            return RepeatedActivityAnalyzer(
                activity_name=activity_a,
                min_occurrences=min_occurrences,
                lifecycle_filter=lifecycle,
                custom_title=custom_title,
            )

        if rule_type == "same_resource":
            if not activity_a:
                raise ValueError("Please select an activity for the Same-Resource rule.")
            return SameResourceAnalyzer(
                activity_name=activity_a,
                min_occurrences=min_occurrences,
                lifecycle_filter=lifecycle,
                custom_title=custom_title,
            )

        if rule_type == "eventually_follows":
            if not activity_a or not activity_b:
                raise ValueError(
                    "Please select both First Activity and Second Activity."
                )
            return EventuallyFollowsAnalyzer(
                first_activity=activity_a,
                second_activity=activity_b,
                lifecycle_filter=lifecycle,
                custom_title=custom_title,
            )

        if rule_type == "date_range":
            return DateRangeAnalyzer(
                start_date=start_date,
                end_date=end_date,
                filter_mode=date_mode,
                timezone_mode=timezone_mode,
                custom_title=custom_title,
            )

        if rule_type == "activity_duration":
            return ActivityDurationAnalyzer(
                first_activity=activity_a,
                second_activity=activity_b,
                occurrence_mode=occurrence_mode,
                threshold_operator=threshold_operator,
                threshold_days=threshold_days,
                lifecycle_filter=lifecycle,
                custom_title=custom_title,
            )

        if rule_type == "case_duration":
            op_to_use = threshold_operator if threshold_operator != "none" else "<="
            return CaseDurationThresholdAnalyzer(
                threshold_operator=op_to_use,
                threshold_days=threshold_days,
                custom_title=custom_title,
            )

        if rule_type == "event_activity_filter":
            return EventActivityFilterAnalyzer(
                match_mode=match_mode,
                pattern=pattern,
                case_sensitive=case_sensitive,
                exclude_matches=exclude_matches,
                custom_title=custom_title,
            )

        if rule_type == "lifecycle_filter":
            return LifecycleFilterAnalyzer(
                lifecycle_values=lifecycle_values,
                custom_title=custom_title,
            )

        if rule_type == "attribute_filter":
            return AttributeFilterAnalyzer(
                attribute_name=attribute_name,
                match_mode=attr_match_mode,
                min_value=min_value,
                max_value=max_value,
                expected_value=expected_value,
                scope=attr_scope,
                case_sensitive=case_sensitive,
                custom_title=custom_title,
            )

        if rule_type == "top_variants":
            return TopVariantsAnalyzer(
                top_k=top_k,
                custom_title=custom_title,
            )

        raise ValueError(f"Unknown analyzer rule_type: {rule_type}")

    @classmethod
    def build_fbpm_suite(cls, available_activities):
        """build all FBPM Chapter 11 analyzers with activity casing resolved for the log."""
        analyzers = []
        for preset in cls.get_fbpm_chapter11_presets():
            resolved_a = cls.resolve_activity_name(
                preset["activity_a"],
                available_activities,
            )
            resolved_b = cls.resolve_activity_name(
                preset["activity_b"],
                available_activities,
            )
            analyzers.append(
                cls.build_analyzer(
                    rule_type=preset["rule_type"],
                    activity_a=resolved_a,
                    activity_b=resolved_b,
                    position=preset["position"],
                    min_occurrences=preset["min_occurrences"],
                    lifecycle=preset["lifecycle"],
                    custom_title=preset["label"],
                )
            )
        return analyzers
