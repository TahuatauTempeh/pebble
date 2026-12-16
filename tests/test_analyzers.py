# unit tests covering Stage 1 Section 8 edge cases plus general-purpose analyzers:
# NotContainsActivityAnalyzer, DateRangeAnalyzer, ActivityDurationAnalyzer, CaseDurationThresholdAnalyzer

import pandas as pd
import pytest

from core.analyzers import (
    ActivityDurationAnalyzer,
    AllCasesAnalyzer,
    AnalysisPresetFactory,
    AttributeFilterAnalyzer,
    CaseDurationThresholdAnalyzer,
    ContainsActivityAnalyzer,
    DateRangeAnalyzer,
    EndpointActivityAnalyzer,
    EventActivityFilterAnalyzer,
    EventuallyFollowsAnalyzer,
    LifecycleFilterAnalyzer,
    NotContainsActivityAnalyzer,
    RepeatedActivityAnalyzer,
    SameResourceAnalyzer,
    TopVariantsAnalyzer,
)
from core.log_loader import EventLogLoader
from tests.synthetic_log_builder import SyntheticLogBuilder


def _build_edge_case_log():
    """construct a synthetic log testing every edge case specified in Stage 1 Section 8."""
    builder = SyntheticLogBuilder()

    # Case 1: O_Accepted appears TWICE -> 11.7 C must count it once; duration = 2 days
    builder.add_event("CASE_DUP_ACCEPT", "A_Create", "2026-01-01 00:00:00+00:00", "complete", "U1")
    builder.add_event("CASE_DUP_ACCEPT", "O_Accepted", "2026-01-02 00:00:00+00:00", "complete", "U1")
    builder.add_event("CASE_DUP_ACCEPT", "O_Accepted", "2026-01-03 00:00:00+00:00", "complete", "U2")

    # Case 2: O_Cancelled in the MIDDLE, followed by other activity -> NOT 11.7 E;
    # later followed by O_Accepted (non-adjacent!) -> YES 11.22
    builder.add_event("CASE_CANCEL_THEN_ACCEPT", "O_Cancelled", "2026-01-01 00:00:00+00:00", "complete", "U1")
    builder.add_event("CASE_CANCEL_THEN_ACCEPT", "W_Call", "2026-01-01 12:00:00+00:00", "complete", "U1")
    builder.add_event("CASE_CANCEL_THEN_ACCEPT", "O_Accepted", "2026-01-02 00:00:00+00:00", "complete", "U2")

    # Case 3: Both O_Refused and O_Accepted -> passes BOTH contains filters;
    # O_Accepted precedes O_Cancelled with no O_Accepted after -> NOT 11.22, YES 11.7 E (ends with O_Cancelled)
    builder.add_event("CASE_BOTH_REFUSED_ACCEPTED", "O_Refused", "2026-01-01 00:00:00+00:00", "complete", "U1")
    builder.add_event("CASE_BOTH_REFUSED_ACCEPTED", "O_Accepted", "2026-01-02 00:00:00+00:00", "complete", "U1")
    builder.add_event("CASE_BOTH_REFUSED_ACCEPTED", "O_Cancelled", "2026-01-04 00:00:00+00:00", "complete", "U1")

    # Case 4: W_Assess Potential Fraud scheduled TWICE, completed ONCE -> NOT 11.15
    builder.add_event("CASE_SCHED_ONLY", "W_Assess potential fraud", "2026-01-01 00:00:00+00:00", "schedule", "U3")
    builder.add_event("CASE_SCHED_ONLY", "W_Assess potential fraud", "2026-01-01 01:00:00+00:00", "schedule", "U3")
    builder.add_event("CASE_SCHED_ONLY", "W_Assess potential fraud", "2026-01-01 02:00:00+00:00", "complete", "U3")

    # Case 5: Two complete by DIFFERENT resources -> YES 11.15, NO 11.18
    builder.add_event("CASE_DIFF_RES", "W_Assess potential fraud", "2026-01-01 00:00:00+00:00", "complete", "U4")
    builder.add_event("CASE_DIFF_RES", "W_Assess potential fraud", "2026-01-01 03:00:00+00:00", "complete", "U5")

    # Case 6: Two complete by SAME resource -> YES 11.15 and YES 11.18
    builder.add_event("CASE_SAME_RES", "W_Assess potential fraud", "2026-01-01 00:00:00+00:00", "complete", "U6")
    builder.add_event("CASE_SAME_RES", "W_Assess potential fraud", "2026-01-01 06:00:00+00:00", "complete", "U6")

    # Case 7: Two complete with EMPTY resources -> YES 11.15, NO 11.18 (blanks never grouped)
    builder.add_event("CASE_BLANK_RES", "W_Assess potential fraud", "2026-01-01 00:00:00+00:00", "complete", "")
    builder.add_event("CASE_BLANK_RES", "W_Assess potential fraud", "2026-01-01 06:00:00+00:00", "complete", "   ")

    return builder.build_event_log()


def test_contains_and_not_contains_with_variant_counts():
    event_log = _build_edge_case_log()

    accepted = ContainsActivityAnalyzer("O_Accepted").run(event_log)
    refused = ContainsActivityAnalyzer("O_Refused").run(event_log)
    not_accepted = NotContainsActivityAnalyzer("O_Accepted").run(event_log)

    accepted_ids = set(accepted.get_matched_cases_df()["case_id"])
    refused_ids = set(refused.get_matched_cases_df()["case_id"])
    not_accepted_ids = set(not_accepted.get_matched_cases_df()["case_id"])

    assert accepted_ids == {
        "CASE_DUP_ACCEPT",
        "CASE_CANCEL_THEN_ACCEPT",
        "CASE_BOTH_REFUSED_ACCEPTED",
    }
    assert accepted.get_matched_case_count() == 3
    assert accepted.get_unique_variant_count() == 3
    assert refused_ids == {"CASE_BOTH_REFUSED_ACCEPTED"}
    assert "CASE_BOTH_REFUSED_ACCEPTED" in accepted_ids & refused_ids
    assert not_accepted_ids == {
        "CASE_SCHED_ONLY",
        "CASE_DIFF_RES",
        "CASE_SAME_RES",
        "CASE_BLANK_RES",
    }
    assert not_accepted.get_unique_variant_count() == 2


def test_endpoint_only_matches_last_event_not_middle_event():
    event_log = _build_edge_case_log()

    canceled_end = EndpointActivityAnalyzer("O_Cancelled", position="last").run(event_log)
    matched_ids = set(canceled_end.get_matched_cases_df()["case_id"])

    assert matched_ids == {"CASE_BOTH_REFUSED_ACCEPTED"}
    assert "CASE_CANCEL_THEN_ACCEPT" not in matched_ids


def test_repeated_complete_and_same_resource_rules():
    event_log = _build_edge_case_log()

    repeated = RepeatedActivityAnalyzer(
        activity_name="W_Assess potential fraud",
        min_occurrences=2,
        lifecycle_filter="complete",
    ).run(event_log)

    same_res = SameResourceAnalyzer(
        activity_name="W_Assess potential fraud",
        min_occurrences=2,
        lifecycle_filter="complete",
    ).run(event_log)

    repeated_ids = set(repeated.get_matched_cases_df()["case_id"])
    same_res_ids = set(same_res.get_matched_cases_df()["case_id"])

    assert "CASE_SCHED_ONLY" not in repeated_ids
    assert repeated_ids == {"CASE_DIFF_RES", "CASE_SAME_RES", "CASE_BLANK_RES"}
    assert same_res_ids == {"CASE_SAME_RES"}
    assert "CASE_DIFF_RES" not in same_res_ids
    assert "CASE_BLANK_RES" not in same_res_ids


def test_eventually_follows_non_adjacent_and_reverse_order():
    event_log = _build_edge_case_log()

    follows = EventuallyFollowsAnalyzer("O_Cancelled", "O_Accepted").run(event_log)
    matched_ids = set(follows.get_matched_cases_df()["case_id"])

    assert matched_ids == {"CASE_CANCEL_THEN_ACCEPT"}
    assert "CASE_BOTH_REFUSED_ACCEPTED" not in matched_ids
    assert follows.get_total_case_count() == 7
    assert follows.get_percentage() == pytest.approx((1 / 7) * 100.0, rel=1e-4)

    evidence = follows.get_evidence_df()
    assert int(evidence.loc[0, "events_between"]) == 1


def test_date_range_analyzer_events_and_cases_modes():
    builder = SyntheticLogBuilder()
    # C1 spans May 20 -> June 05 (2 events before June 1, 2 after)
    builder.add_event("C1", "Pre", "2026-05-20 10:00:00+00:00")
    builder.add_event("C1", "Start", "2026-06-01 00:00:00+00:00")
    builder.add_event("C1", "End", "2026-06-05 00:00:00+00:00")
    # C2 lies fully in June
    builder.add_event("C2", "Start", "2026-06-02 00:00:00+00:00")
    builder.add_event("C2", "End", "2026-06-03 00:00:00+00:00")
    event_log = builder.build_event_log()

    events_filter = DateRangeAnalyzer(start_date="2026-06-01", filter_mode="events")
    events_res = events_filter.run(event_log)
    assert events_res.get_matched_case_count() == 2
    assert events_res.get_unique_variant_count() == 1
    # C1 trimmed to 4 days, C2 = 1 day -> mean = 2.5 days
    assert events_res.get_mean_cycle_time_days() == pytest.approx(2.5, rel=1e-4)

    sublog = events_filter.build_sublog(event_log, events_res)
    assert sublog.get_total_events() == 4
    assert sublog.get_unique_variant_count() == 1

    starting_res = DateRangeAnalyzer(
        start_date="2026-06-01",
        filter_mode="cases_starting",
    ).run(event_log)
    assert set(starting_res.get_matched_cases_df()["case_id"]) == {"C2"}


def test_activity_duration_and_case_duration_thresholds():
    builder = SyntheticLogBuilder()
    # C1: Step_A -> Step_B = 2.0 days (total trace = 3.0 days)
    builder.add_event("C1", "Prep", "2026-01-01 00:00:00+00:00")
    builder.add_event("C1", "Step_A", "2026-01-02 00:00:00+00:00")
    builder.add_event("C1", "Step_B", "2026-01-04 00:00:00+00:00")
    # C2: Step_A -> Step_B = 5.0 days (different variant)
    builder.add_event("C2", "Step_A", "2026-01-01 00:00:00+00:00")
    builder.add_event("C2", "Wait", "2026-01-03 00:00:00+00:00")
    builder.add_event("C2", "Step_B", "2026-01-06 00:00:00+00:00")
    event_log = builder.build_event_log()

    all_pairs = ActivityDurationAnalyzer("Step_A", "Step_B").run(event_log)
    assert all_pairs.get_matched_case_count() == 2
    assert all_pairs.get_mean_cycle_time_days() == pytest.approx(3.5, rel=1e-4)

    under_3 = ActivityDurationAnalyzer(
        "Step_A", "Step_B", threshold_operator="<=", threshold_days=3.0
    ).run(event_log)
    over_3 = ActivityDurationAnalyzer(
        "Step_A", "Step_B", threshold_operator=">", threshold_days=3.0
    ).run(event_log)

    assert set(under_3.get_matched_cases_df()["case_id"]) == {"C1"}
    assert under_3.get_unique_variant_count() == 1
    assert set(over_3.get_matched_cases_df()["case_id"]) == {"C2"}
    assert over_3.get_unique_variant_count() == 1

    cycle_over_4 = CaseDurationThresholdAnalyzer(">", 4.0).run(event_log)
    assert set(cycle_over_4.get_matched_cases_df()["case_id"]) == {"C2"}


def test_analyzers_work_generically_on_different_dataset_without_lifecycle():
    """verify analyzers work on a sepsis-like healthcare log without lifecycle column."""
    sepsis_df = pd.DataFrame({
        "case:concept:name": ["P1", "P1", "P1", "P2", "P2", "P2"],
        "concept:name": [
            "ER Registration", "Leucocytes", "Release A",
            "ER Registration", "CRP", "Admission NC",
        ],
        "time:timestamp": [
            "2026-02-01 08:00:00+00:00",
            "2026-02-01 09:00:00+00:00",
            "2026-02-02 08:00:00+00:00",
            "2026-02-03 10:00:00+00:00",
            "2026-02-03 11:00:00+00:00",
            "2026-02-03 14:00:00+00:00",
        ],
    })
    sepsis_log = EventLogLoader().prepare_dataframe(sepsis_df, file_path="sepsis_mock.xes")

    assert sepsis_log.has_lifecycle() is False
    assert sepsis_log.has_resource() is False

    all_res = AllCasesAnalyzer().run(sepsis_log)
    assert all_res.get_matched_case_count() == 2

    end_release = EndpointActivityAnalyzer("Release A", position="last").run(sepsis_log)
    assert set(end_release.get_matched_cases_df()["case_id"]) == {"P1"}

    er_to_admission = EventuallyFollowsAnalyzer("ER Registration", "Admission NC").run(sepsis_log)
    assert set(er_to_admission.get_matched_cases_df()["case_id"]) == {"P2"}


def test_date_range_cases_with_events_mode():
    builder = SyntheticLogBuilder()
    builder.add_event("C1", "Pre", "2026-05-20 10:00:00+00:00")
    builder.add_event("C1", "Mid", "2026-06-01 00:00:00+00:00")
    builder.add_event("C1", "Post", "2026-07-02 00:00:00+00:00")
    builder.add_event("C2", "OnlyMay", "2026-05-25 00:00:00+00:00")
    event_log = builder.build_event_log()

    res = DateRangeAnalyzer(
        start_date="2026-06-01",
        end_date="2026-06-30",
        filter_mode="cases_with_events",
        timezone_mode="original",
    ).run(event_log)
    assert set(res.get_matched_cases_df()["case_id"]) == {"C1"}
    # cases_with_events keeps ALL 3 events of C1 (Pre, Mid, Post)
    assert res.get_matched_event_count() == 3
    assert res.get_unique_activity_count() == 3


def test_event_activity_filter_prefix_contains_and_exclude():
    builder = SyntheticLogBuilder()
    builder.add_event("C1", "Step_Alpha", "2026-01-01 00:00:00+00:00")
    builder.add_event("C1", "Check_Beta", "2026-01-02 00:00:00+00:00")
    builder.add_event("C1", "Step_Gamma", "2026-01-03 00:00:00+00:00")
    builder.add_event("C2", "Other_Only", "2026-01-04 00:00:00+00:00")
    event_log = builder.build_event_log()

    prefix_res = EventActivityFilterAnalyzer(match_mode="prefix", pattern="step_").run(event_log)
    assert set(prefix_res.get_matched_cases_df()["case_id"]) == {"C1"}
    assert prefix_res.get_matched_event_count() == 2
    assert prefix_res.get_unique_activity_count() == 2

    excl_res = EventActivityFilterAnalyzer(
        match_mode="contains", pattern="Beta", exclude_matches=True, case_sensitive=True
    ).run(event_log)
    assert excl_res.get_matched_case_count() == 2
    assert excl_res.get_matched_event_count() == 3


def test_lifecycle_filter_and_disappeared_activities():
    builder = SyntheticLogBuilder()
    builder.add_event("C1", "Task_Both", "2026-01-01 00:00:00+00:00", lifecycle="start")
    builder.add_event("C1", "Task_Both", "2026-01-01 01:00:00+00:00", lifecycle="complete")
    builder.add_event("C1", "Task_ScheduleOnly", "2026-01-01 02:00:00+00:00", lifecycle="schedule")
    builder.add_event("C2", "Task_StartOnly", "2026-01-02 00:00:00+00:00", lifecycle="start")
    event_log = builder.build_event_log()

    complete_res = LifecycleFilterAnalyzer(["COMPLETE"]).run(event_log)
    assert set(complete_res.get_matched_cases_df()["case_id"]) == {"C1"}
    assert complete_res.get_matched_event_count() == 1
    assert complete_res.get_unique_activity_count() == 1
    evidence_activities = set(complete_res.get_evidence_df()["activity"])
    assert evidence_activities == {"Task_ScheduleOnly", "Task_StartOnly"}
    assert any("Disappeared activities (2)" in note for note in complete_res.get_notes())


def test_attribute_filter_numeric_range_and_text_scopes():
    raw_df = pd.DataFrame({
        "case:concept:name": ["C1", "C1", "C2", "C2", "C3", "C3"],
        "concept:name": ["Init", "Done", "Init", "Done", "Init", "Done"],
        "time:timestamp": [
            "2026-01-01 00:00:00+00:00", "2026-01-02 00:00:00+00:00",
            "2026-01-03 00:00:00+00:00", "2026-01-04 00:00:00+00:00",
            "2026-01-05 00:00:00+00:00", "2026-01-06 00:00:00+00:00",
        ],
        "case:score": ["50", "50", "150", "150", "not_a_number", "not_a_number"],
        "channel": ["web", "mobile", "web", "web", "branch", "branch"],
    })
    event_log = EventLogLoader().prepare_dataframe(raw_df, file_path="attr_test.xes")

    range_res = AttributeFilterAnalyzer(
        attribute_name="case:score",
        match_mode="numeric_range",
        min_value=50,
        max_value=150,
        scope="case",
    ).run(event_log)
    assert set(range_res.get_matched_cases_df()["case_id"]) == {"C1", "C2"}
    assert range_res.get_matched_event_count() == 4

    event_scope_res = AttributeFilterAnalyzer(
        attribute_name="channel",
        match_mode="equals",
        expected_value="mobile",
        scope="event",
    ).run(event_log)
    assert set(event_scope_res.get_matched_cases_df()["case_id"]) == {"C1"}
    assert event_scope_res.get_matched_event_count() == 1
    assert event_scope_res.get_unique_activity_count() == 1


def test_endpoint_both_positions_and_top_variants():
    builder = SyntheticLogBuilder()
    # Variant 1 (2 cases): Start -> End
    builder.add_event("C1", "Start", "2026-01-01 00:00:00+00:00")
    builder.add_event("C1", "End", "2026-01-02 00:00:00+00:00")
    builder.add_event("C2", "Start", "2026-01-03 00:00:00+00:00")
    builder.add_event("C2", "End", "2026-01-04 00:00:00+00:00")
    # Variant 2 (1 case): Start -> Mid -> End
    builder.add_event("C3", "Start", "2026-01-05 00:00:00+00:00")
    builder.add_event("C3", "Mid", "2026-01-06 00:00:00+00:00")
    builder.add_event("C3", "End", "2026-01-07 00:00:00+00:00")
    # Variant 3 (1 case): Start -> Cancel
    builder.add_event("C4", "Start", "2026-01-08 00:00:00+00:00")
    builder.add_event("C4", "Cancel", "2026-01-09 00:00:00+00:00")
    event_log = builder.build_event_log()

    both_res = EndpointActivityAnalyzer(
        position="both", start_activity="Start", end_activity="End"
    ).run(event_log)
    assert set(both_res.get_matched_cases_df()["case_id"]) == {"C1", "C2", "C3"}

    top1_res = TopVariantsAnalyzer(top_k=1).run(event_log)
    assert set(top1_res.get_matched_cases_df()["case_id"]) == {"C1", "C2"}
    assert len(top1_res.get_evidence_df()) == 1
    assert int(top1_res.get_evidence_df().loc[0, "case_count"]) == 2

    # verify PresetFactory wires all new rule types cleanly
    built = AnalysisPresetFactory.build_analyzer(rule_type="top_variants", top_k=2)
    assert isinstance(built, TopVariantsAnalyzer)
    assert built.run(event_log).get_matched_case_count() == 3

    built_both = AnalysisPresetFactory.build_analyzer(
        rule_type="endpoint", position="both", activity_a="Start", activity_b="Cancel"
    )
    assert set(built_both.run(event_log).get_matched_cases_df()["case_id"]) == {"C4"}
