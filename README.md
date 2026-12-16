# Process Mining Workbench (PM4Py Desktop Application)

A general-purpose desktop process mining application built with **Python**, **PM4Py**, and **Tkinter**, designed cleanly with **Object-Oriented Programming (OOP)** principles. It works with **any** valid `.xes` or `.xes.gz` event log (including BPIC17, Sepsis Cases, port logistics logs, or custom event logs).

---

## Architecture & OOP Design

The codebase is split into clean, single-responsibility modules demonstrating all four OOP pillars:

- **Encapsulation (`models/`)**:
  - `EventLogData` encapsulates the loaded DataFrame, schema column mapping, metadata, cached full-trace case durations, ranked case variants, `O(1)` case slice index, and sublog creation helpers.
  - `AnalysisResult`, `DiscoveryResult`, `SoundnessResult`, and `QualityMetrics` expose clean getters/setters and formatting helpers.
- **Abstraction (`ABC` + `@abstractmethod`)**:
  - `BaseCaseAnalyzer` (`core/analyzers/base_analyzer.py`) defines the shared template workflow for every case-level query and sublog builder.
  - `BaseProcessMiner` (`core/discovery/base_miner.py`) defines the shared discovery & timing contract.
  - `BasePetriNetRenderer` (`core/discovery/petri_net_renderer.py`) defines Petri net rendering to PNG/SVG.
  - `BaseExporter` (`core/exporter.py`) defines `.csv` and `.xes`/`.xes.gz` export behavior.
  - `BasePanel` (`ui/base_panel.py`) defines the tab panel interface (`get_tab_title`, `on_log_loaded`, `reset_view`).
- **Inheritance**:
  - `AllCasesAnalyzer`, `ContainsActivityAnalyzer`, `NotContainsActivityAnalyzer`, `EndpointActivityAnalyzer`, `RepeatedActivityAnalyzer`, `EventuallyFollowsAnalyzer`, `DateRangeAnalyzer`, `ActivityDurationAnalyzer`, `CaseDurationThresholdAnalyzer`, `EventActivityFilterAnalyzer`, `LifecycleFilterAnalyzer`, `AttributeFilterAnalyzer`, and `TopVariantsAnalyzer` inherit from `BaseCaseAnalyzer`.
  - `SameResourceAnalyzer` inherits from `RepeatedActivityAnalyzer` (multilevel inheritance), reusing `_select_target_events()` before applying same-resource grouping and empty-resource exclusion.
  - `AlphaProcessMiner`, `HeuristicsProcessMiner`, and `InductiveProcessMiner` inherit from `BaseProcessMiner`.
  - `GraphvizPetriNetRenderer` and `MatplotlibPetriNetRenderer` inherit from `BasePetriNetRenderer`.
  - `OverviewPanel`, `QueryPanel`, `CaseExplorerPanel`, and `DiscoveryPanel` inherit from `BasePanel`.
- **Polymorphism**:
  - `QueryPanel` executes any analyzer through `analyzer.run(event_log)` and chains/exports sublogs via `analyzer.build_sublog(event_log, result)`.
  - `DiscoveryPanel` runs any miner through `miner.discover(event_log)` and renders through `renderer.render_to_file(...)` (automatically using PM4Py Graphviz when `dot` is installed or falling back cleanly to the built-in Sugiyama layered Matplotlib renderer).
  - `ProcessMiningApp` updates tabs via `panel.on_log_loaded(event_log)` and supports promoting/restoring filtered sublogs.

---

## Project Structure

```text
Data Mining Kelompok/
├── main.py                              # Application entrypoint
├── requirements.txt                     # Python dependencies
├── README.md                            # Project documentation
├── models/                              # Encapsulated data models
│   ├── event_log_data.py
│   ├── analysis_result.py
│   └── discovery_result.py
├── core/                                # Business logic & PM4Py services
│   ├── log_loader.py                    # XES & XES.GZ loader + validator
│   ├── log_overview.py                  # Overview stats, variants, frequencies, env versions
│   ├── case_explorer.py                 # Case search & O(1) ordered trace viewer
│   ├── exporter.py                      # CSV & XES/XES.GZ sublog exporters
│   ├── analyzers/                       # General-purpose polymorphic analyzers
│   │   ├── base_analyzer.py
│   │   ├── all_cases_analyzer.py
│   │   ├── contains_activity_analyzer.py
│   │   ├── not_contains_activity_analyzer.py
│   │   ├── endpoint_activity_analyzer.py
│   │   ├── repeated_activity_analyzer.py
│   │   ├── same_resource_analyzer.py
│   │   ├── eventually_follows_analyzer.py
│   │   ├── date_range_analyzer.py
│   │   ├── activity_duration_analyzer.py
│   │   ├── case_duration_threshold_analyzer.py
│   │   ├── event_activity_filter_analyzer.py
│   │   ├── lifecycle_filter_analyzer.py
│   │   ├── attribute_filter_analyzer.py
│   │   ├── top_variants_analyzer.py
│   │   └── preset_factory.py            # Optional one-click FBPM Ch.11 presets
│   └── discovery/                       # Process discovery, evaluation & rendering
│       ├── base_miner.py
│       ├── alpha_miner.py
│       ├── heuristics_miner.py
│       ├── inductive_miner.py
│       ├── model_evaluator.py
│       └── petri_net_renderer.py
├── ui/                                  # Modular Tkinter GUI
│   ├── theme.py
│   ├── worker.py                        # Background thread runner (non-blocking UI)
│   ├── base_panel.py
│   ├── overview_panel.py
│   ├── query_panel.py
│   ├── case_explorer_panel.py
│   ├── discovery_panel.py
│   └── main_window.py
└── tests/                               # Synthetic XES unit test suite (pytest)
    ├── synthetic_log_builder.py
    ├── test_log_loader_and_overview.py
    ├── test_analyzers.py
    └── test_discovery_and_evaluation.py
```

---

## Installation & Running

1. Install Python 3.10+ (with built-in Tkinter).
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
   *(Optional: install system Graphviz so `dot` is on `PATH` if you prefer PM4Py's native Graphviz layout; otherwise the built-in Sugiyama layered Matplotlib renderer works automatically with zero extra setup.)*
3. Launch the desktop app:
   ```bash
   python3 main.py
   ```
4. Run the unit tests:
   ```bash
   pytest -v
   ```

---

## Using the Application

1. **Import XES / .GZ:** Click **Import XES / .GZ...** in the top header and pick any `.xes` or `.xes.gz` event log.
2. **Tab 1 — Overview & Log Status:** View total cases, total events, unique activities, **unique case variants**, **longest/shortest case IDs & variants**, activity frequencies, sortable case durations, ranked variant sequences, and detected attributes.
3. **Tab 2 — Case Query & Analysis:**
   - Build general-purpose queries on **any dataset**: `All Cases`, `Contains Activity`, `Does Not Contain Activity`, `Endpoint Activity (First / Last / Both)`, `Repeated Activity`, `Same Resource`, `Eventually Follows`, `Date / Timeframe Filter` (with **original log timezone** preservation + UTC toggle and `cases_with_events` mode), `Activity-to-Activity Duration (A -> B)` (with optional `<= / < / >= / >` threshold in days), `Case Duration Threshold`, `Event Activity Filter (Prefix / Contains / Suffix / Exact)`, `Lifecycle Filter (Transitions)` (including disappeared-activity tracking), `Attribute Filter (Numeric Range / Equals / Contains)`, and `Top-K Frequent Variants`.
   - Inspect **Filtered Events**, **Unique Activities**, **Matched Cases**, **Event Evidence**, and the paginated **Filtered Event Log** preview tab, or click **Use as Active Log** / **Export Sublog (.xes / .gz)** to chain and save sublogs.
4. **Tab 3 — Case Explorer:** Search any case ID (across the active log or latest analysis) to inspect its ordered trace, variant, cycle time, and highlighted matching evidence.
5. **Tab 4 — Process Discovery & Evaluation:**
   - Run **Alpha Miner**, **Heuristics Miner**, or **Inductive Miner**, or click **Compare All 3 Miners** to compute a side-by-side comparison table showing **Places**, **Visible** and **Silent** transitions, **Arcs**, **Soundness**, **Fitness**, **Precision**, **Generalization**, and **Simplicity**.
   - Zoom/pan/fit the rendered Petri net (scroll wheel, trackpad, or buttons), switch LR/TB layout, and export **PNG**, **SVG**, or **Metrics CSV**.
