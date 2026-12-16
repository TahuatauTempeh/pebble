# Testing Guide

**Pebble** includes an automated `pytest` test suite built around synthetic XES logs (`tests/synthetic_log_builder.py`) so all core logic can be verified independently of external datasets.

## Running the Suite

```bash
python3 -m pytest -v
```

## Coverage Areas

- **`tests/test_log_loader_and_overview.py`**:
  - Plain `.xes` and gzipped `.xes.gz` round-trip loading
  - Variant ranking and longest/shortest case extraction
  - Missing required attribute validation
  - Stable timestamp tie-breaking order
  - Raw XML timestamp extraction preserving original timezone offsets (e.g., `+01:00` vs `UTC`) across midnight boundaries
  - CSV, filtered XES sublog, and discovery metrics CSV exports (including `Visible Transitions` and `Silent Transitions`)
- **`tests/test_analyzers.py`**:
  - Case inclusion/exclusion and variant counts
  - Endpoint filtering (`first`, `last`, and combined `both`)
  - Repeated activity and same-resource grouping
  - Non-adjacent eventually-follows ordering
  - Date range filtering (`events`, `cases_with_events`, `cases_starting`, `cases_contained`)
  - Activity-pair and case-level duration thresholds
  - Event-level activity pattern filtering (`prefix`, `contains`, `suffix`, `exact`, `exclude_matches`)
  - Lifecycle filtering and disappeared-activity reporting
  - General attribute filtering (`numeric_range`, `equals`, `contains`) at `case` and `event` scopes
  - Top-K frequent variants filtering and `AnalysisPresetFactory` wiring
- **`tests/test_discovery_and_evaluation.py`**:
  - Alpha, Heuristics, and Inductive miners
  - Soundness checks and fitness/precision/generalization/simplicity evaluation
  - Petri net rendering, subset slicing, metric timeouts, and background worker jobs
- **`tests/test_new_features.py`**:
  - Resource frequency tables and attribute value distribution inspections (including missing values)
  - Custom column remapping via `EventLogLoader.remap_log`
  - Composable `FilterStack` manipulation, sequential log application, and JSON save/load round-trips
  - `ProcessMapBuilder` (frequency & performance overlays, activity/path sliders) and Graphviz/Matplotlib DFG rendering
  - `PnmlModelExporter` and `RunSummaryJsonExporter` outputs
  - End-to-end headless CLI smoke run of `scripts/inspect_log.py`
