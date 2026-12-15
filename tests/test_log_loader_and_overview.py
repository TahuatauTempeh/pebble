# unit tests for EventLogLoader, LogOverviewCalculator, CaseExplorerService, variants, and exporters

import pandas as pd
import pytest

from core.analyzers.all_cases_analyzer import AllCasesAnalyzer
from core.case_explorer import CaseExplorerService
from core.exporter import CaseListCsvExporter, SummaryCsvExporter, XesSublogExporter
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
