# Architecture & Project Structure

**Pebble** separates data models, event-log processing/PM4Py services, and the Tkinter user interface into modular packages so core analytics stay independent of the GUI.

## OOP Design Highlights

- **Encapsulation (`models/`)**:
  - `EventLogData` stores the loaded DataFrame, schema mappings, cached durations, ranked variants, `O(1)` case slice index, original wall-clock timestamps (`_local_timestamp`), and sublog slicing methods.
  - `AnalysisResult`, `DiscoveryResult`, `SoundnessResult`, and `QualityMetrics` wrap outputs with clean getters and summary serializers.
- **Abstraction (`ABC` + `@abstractmethod`)**:
  - `BaseCaseAnalyzer` (`core/analyzers/base_analyzer.py`) defines the shared query and sublog template workflow.
  - `BaseProcessMiner` (`core/discovery/base_miner.py`), `BasePetriNetRenderer` (`core/discovery/petri_net_renderer.py`), `BaseExporter` (`core/exporter.py`), and `BasePanel` (`ui/base_panel.py`) define uniform contracts across miners, renderers, exporters, and UI views.
- **Inheritance & Polymorphism**:
  - All 13 analyzers inherit from `BaseCaseAnalyzer` (with `SameResourceAnalyzer` extending `RepeatedActivityAnalyzer`).
  - `AlphaProcessMiner`, `HeuristicsProcessMiner`, and `InductiveProcessMiner` inherit from `BaseProcessMiner`.
  - `OverviewPanel`, `QueryPanel`, `CaseExplorerPanel`, and `DiscoveryPanel` inherit from `BasePanel` and respond uniformly to `on_log_loaded()`, `reset_view()`, and `apply_theme()`.
- **Non-Blocking Workers (`ui/worker.py`)**:
  - `BackgroundTaskRunner` handles file I/O and pandas queries on daemon threads.
  - `ProcessTaskRunner` isolates CPU-heavy PM4Py discovery and conformance evaluation in spawned child processes with live elapsed timing and safe cancellation.

## Project Structure

```text
Data Mining Kelompok/
├── main.py                              # Application entrypoint
├── requirements.txt                     # Python dependencies
├── README.md                            # Concise project overview
├── assets/
│   └── pebble_logo.png                  # Transparent wordmark logo
├── docs/
│   ├── user-guide.md                    # Detailed feature & workflow guide
│   ├── architecture.md                  # OOP architecture & module layout
│   └── testing.md                       # Test suite documentation
├── models/                              # Encapsulated data models
│   ├── event_log_data.py
│   ├── analysis_result.py
│   └── discovery_result.py
├── core/                                # Business logic & PM4Py services
│   ├── log_loader.py                    # XES / XES.GZ loader + raw XML timestamp extraction
│   ├── log_overview.py                  # Overview stats, variants, frequencies, env info
│   ├── case_explorer.py                 # Case search & O(1) ordered trace lookup
│   ├── exporter.py                      # CSV & XES/XES.GZ exporters
│   ├── analyzers/                       # Polymorphic query & filter analyzers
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
│   │   └── preset_factory.py
│   └── discovery/                       # Process discovery, evaluation & rendering
│       ├── base_miner.py
│       ├── alpha_miner.py
│       ├── heuristics_miner.py
│       ├── inductive_miner.py
│       ├── model_evaluator.py
│       ├── discovery_worker.py
│       └── petri_net_renderer.py
├── ui/                                  # Modular Tkinter GUI
│   ├── theme.py                         # 5 live themes & rounded pill button styling
│   ├── segmented_nav.py                 # Chrona-inspired sliding segmented pill navbar
│   ├── worker.py                        # Background thread & spawned process runners
│   ├── tour_overlay.py                  # Floating per-page '?' callout bubble overlay
│   ├── help_dialog.py                   # Multi-topic Help & User Guide dialog
│   ├── base_panel.py                    # Shared KPI cards, zebra treeviews & theme hooks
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
