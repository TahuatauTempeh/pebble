# unit tests for EventLogLoader, LogOverviewCalculator, CaseExplorerService, variants, and exporters

import pandas as pd
import pytest

from core.analyzers.all_cases_analyzer import AllCasesAnalyzer
from core.analyzers.date_range_analyzer import DateRangeAnalyzer
from core.case_explorer import CaseExplorerService
from core.discovery.inductive_miner import InductiveProcessMiner
from core.exporter import (
    CaseListCsvExporter,
    DiscoveryMetricsCsvExporter,
    SummaryCsvExporter,
    XesSublogExporter,
)
from core.log_loader import EventLogLoader
from core.log_overview import LogOverviewCalculator
from tests.synthetic_log_builder import SyntheticLogBuilder


def test_load_plain_and_gzipped_xes_round_trip(tmp_path):
    builder = SyntheticLogBuilder()
    builder.add_event("C1", "Start", "2026-01-01 08:00:00+00:00", "complete", "R1")
    builder.add_event("C1", "End", "2026-01-02 08:00:00+00:00", "complete", "R2")
    builder.add_event("C2", "Start", "2026-01-03 10:00:00+00:00", "complete", "R1")
    builder.add_event("C2", "End", "2026-01-05 10:00:00+00:00", "complete", "R1")

    plain_path = str(tmp_path / "sample.xes")
    gz_path = str(tmp_path / "sample.xes.gz")
    builder.write_xes(plain_path, compress_gzip=False)
    builder.write_xes(gz_path, compress_gzip=True)

    loader = EventLogLoader()
    log_plain = loader.load_from_file(plain_path)
    log_gz = loader.load_from_file(gz_path)

    assert log_plain.get_total_cases() == 2
    assert log_plain.get_total_events() == 4
    assert log_gz.get_total_cases() == 2
    assert log_gz.get_total_events() == 4

    summary = LogOverviewCalculator().build_summary(log_plain)
    # C1 = 1 day, C2 = 2 days -> mean = 1.5 days
    assert summary["mean_cycle_time_days"] == pytest.approx(1.5, rel=1e-4)
    assert summary["has_lifecycle"] is True
    assert summary["has_resource"] is True
    assert summary["unique_variants"] == 1
    assert summary["longest_case"]["case_id"] == "C2"
    assert summary["shortest_case"]["case_id"] == "C1"


def test_variants_ranking_and_extremes():
    builder = SyntheticLogBuilder()
    # Two cases share Start -> End, one case has Start -> Check -> End (longest)
    builder.add_event("C1", "Start", "2026-01-01 08:00:00+00:00")
    builder.add_event("C1", "End", "2026-01-01 14:00:00+00:00")
    builder.add_event("C2", "Start", "2026-01-02 08:00:00+00:00")
    builder.add_event("C2", "End", "2026-01-03 08:00:00+00:00")
    builder.add_event("C3", "Start", "2026-01-04 08:00:00+00:00")
    builder.add_event("C3", "Check", "2026-01-05 08:00:00+00:00")
    builder.add_event("C3", "End", "2026-01-08 08:00:00+00:00")

    event_log = builder.build_event_log()
    variants_df = event_log.get_variants_summary_df()

    assert event_log.get_unique_variant_count() == 2
    assert variants_df.loc[0, "variant_name"] == "Variant 1"
    assert int(variants_df.loc[0, "case_count"]) == 2
    assert variants_df.loc[0, "variant_trace"] == "Start -> End"
    assert variants_df.loc[1, "variant_name"] == "Variant 2"
    assert int(variants_df.loc[1, "case_count"]) == 1

    longest = event_log.get_longest_case()
    shortest = event_log.get_shortest_case()
    assert longest["case_id"] == "C3"
    assert longest["variant_name"] == "Variant 2"
    assert shortest["case_id"] == "C1"
    assert shortest["variant_name"] == "Variant 1"


def test_missing_required_column_raises_clear_error():
    bad_df = pd.DataFrame({
        "case:concept:name": ["C1"],
        "concept:name": ["A"],
        # missing time:timestamp
    })
    loader = EventLogLoader()
    with pytest.raises(ValueError, match="Required attribute"):
        loader.prepare_dataframe(bad_df)


def test_timestamp_ties_preserve_original_file_order():
    builder = SyntheticLogBuilder()
    builder.add_event("C1", "First_Event", "2026-01-01 10:00:00+00:00")
    builder.add_event("C1", "Second_Event", "2026-01-01 10:00:00+00:00")
    builder.add_event("C1", "Third_Event", "2026-01-01 10:00:00+00:00")
    event_log = builder.build_event_log()

    trace = CaseExplorerService().get_case_trace(event_log, "C1")
    assert trace["activity"].tolist() == ["First_Event", "Second_Event", "Third_Event"]


def test_csv_and_xes_sublog_exporters_write_valid_files(tmp_path):
    builder = SyntheticLogBuilder()
    builder.add_event("C1", "A", "2026-01-01 00:00:00+00:00")
    builder.add_event("C1", "B", "2026-01-02 00:00:00+00:00")
    builder.add_event("C2", "A", "2026-01-03 00:00:00+00:00")
    event_log = builder.build_event_log()

    result = AllCasesAnalyzer().run(event_log)
    summary_csv = str(tmp_path / "summary.csv")
    cases_csv = str(tmp_path / "cases.csv")

    SummaryCsvExporter().export(result, summary_csv)
    CaseListCsvExporter().export(result, cases_csv)

    summary_df = pd.read_csv(summary_csv)
    cases_df = pd.read_csv(cases_csv)
    assert int(summary_df.loc[0, "Matched Cases"]) == 2
    assert int(summary_df.loc[0, "Unique Variants"]) == 2
    assert set(cases_df["case_id"]) == {"C1", "C2"}

    # export filtered sublog to both .xes and .xes.gz and reload
    sublog = event_log.create_sublog_from_case_ids(["C1"], label_suffix="only_c1")
    sub_xes = str(tmp_path / "sub.xes")
    sub_gz = str(tmp_path / "sub.xes.gz")
    XesSublogExporter().export(sublog, sub_xes)
    XesSublogExporter().export(sublog, sub_gz)

    reloaded_xes = EventLogLoader().load_from_file(sub_xes)
    reloaded_gz = EventLogLoader().load_from_file(sub_gz)
    assert reloaded_xes.get_total_cases() == 1
    assert reloaded_xes.get_total_events() == 2
    assert reloaded_gz.get_total_cases() == 1
    assert reloaded_gz.get_total_events() == 2
    assert reloaded_xes.get_local_timestamp_column() not in reloaded_xes.get_available_columns()


def test_raw_xes_preserves_original_timezone_across_midnight(tmp_path):
    """ensure EventLogLoader extracts raw XML wall-clock offsets before PM4Py UTC conversion."""
    xes_content = """<?xml version="1.0" encoding="UTF-8" ?>
<log xes.version="1.0" xes.features="nested-attributes" xmlns="http://www.xes-standard.org/">
  <trace>
    <string key="concept:name" value="T_MIDNIGHT"/>
    <event>
      <string key="concept:name" value="Start"/>
      <date key="time:timestamp" value="2011-11-01T00:30:00.000+01:00"/>
    </event>
    <event>
      <date value="2011-11-30T23:45:00+01:00" key="time:timestamp"/>
      <string key="concept:name" value="Complete"/>
    </event>
  </trace>
</log>
"""
    xes_path = str(tmp_path / "tz_offset.xes")
    with open(xes_path, "w", encoding="utf-8") as handle:
        handle.write(xes_content)

    event_log = EventLogLoader().load_from_file(xes_path)
    assert "+01:00" in event_log.get_detected_timezones()
    assert event_log.has_local_timestamps() is True

    # November window in original +01:00 wall clock keeps BOTH events (Nov 1 00:30 & Nov 30 23:45)
    orig_res = DateRangeAnalyzer(
        start_date="2011-11-01",
        end_date="2011-11-30",
        filter_mode="events",
        timezone_mode="original",
    ).run(event_log)
    assert orig_res.get_matched_case_count() == 1
    assert orig_res.get_matched_event_count() == 2

    # In UTC, 2011-11-01T00:30+01:00 becomes 2011-10-31T23:30Z, leaving only 1 event in November
    utc_res = DateRangeAnalyzer(
        start_date="2011-11-01",
        end_date="2011-11-30",
        filter_mode="events",
        timezone_mode="utc",
    ).run(event_log)
    assert utc_res.get_matched_case_count() == 1
    assert utc_res.get_matched_event_count() == 1


def test_discovery_metrics_csv_exports_visible_and_silent_transitions(tmp_path):
    builder = SyntheticLogBuilder()
    builder.add_event("C1", "A", "2026-01-01 00:00:00+00:00")
    builder.add_event("C1", "B", "2026-01-02 00:00:00+00:00")
    builder.add_event("C2", "A", "2026-01-03 00:00:00+00:00")
    event_log = builder.build_event_log()

    disc_res = InductiveProcessMiner(noise_threshold=0.0).discover(event_log)
    metrics_csv = str(tmp_path / "discovery_metrics.csv")
    DiscoveryMetricsCsvExporter().export(disc_res, metrics_csv)

    metrics_df = pd.read_csv(metrics_csv)
    assert "Visible Transitions" in metrics_df.columns
    assert "Silent Transitions" in metrics_df.columns
    assert int(metrics_df.loc[0, "Visible Transitions"]) == disc_res.get_visible_transition_count()
    assert int(metrics_df.loc[0, "Silent Transitions"]) == disc_res.get_silent_transition_count()
