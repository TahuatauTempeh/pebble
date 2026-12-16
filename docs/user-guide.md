# Pebble User Guide

**Pebble** works with any valid `.xes` or `.xes.gz` event log (e.g., BPI Challenge logs, Sepsis Cases, port logistics, or custom event logs).

## Top Bar & Themes

- **Import XES / .GZ...**: Open any plain `.xes` or gzip-compressed `.xes.gz` event log. Pebble automatically validates required attributes (`case:concept:name`, `concept:name`, `time:timestamp`), extracts raw XML wall-clock timezone offsets before UTC normalization, and sorts traces stably.
- **Column Map...** (sub-header bar): Remap `Case ID`, `Activity`, `Timestamp`, `Lifecycle`, or `Resource` columns after loading (for example, mapping `org:group` as Resource on logs without `org:resource`).
- **Filter Stack (K)...** (sub-header bar): Inspect, reorder, remove, clear, save (`.json`), and reload multi-step filter pipelines across sessions.
- **Restore**: When working inside a filtered sublog or filter stack, click **Restore** to switch back to the full imported dataset.
- **Navigation**: Switch seamlessly between **Overview**, **Map**, **Filter & Query**, **Cases**, and **Discovery**.
- **Theme Switcher**: Switch live between 11 UI themes:
  - Soft/Light: `Disco Soft`, `Nordic Mist`, `Warm Paper`, `Forest Sage`
  - Soft Night-Eye: `Midnight Dark`, `Twilight Mocha`, `Deep Pine`, `Dusk Lavender`
  - High-Contrast: `Obsidian Neon`, `Cobalt Crisp`, `Crimson Ink`
- **Page Hints (`?`) vs Help Guide (`Help`)**:
  - Click **`?`** in the top-right bar to pop up context-sensitive callout bubbles pointing directly to controls on whichever page you are viewing (click any bubble or press `Esc` to close).
  - Click **`Help`** to open the full multi-topic tutorial guide window.

## 1. Overview

Use the left **Statistics Views** sidebar to move cleanly between views:

- **Global Statistics**: Total cases, total events, unique activities, case variants, mean/median cycle time, longest/shortest case extremes, time range, and detected XES attributes.
- **Activity Frequencies**: Event counts, unique cases, event share (%), and case coverage (%) per activity.
- **Resources**: Event share and case coverage per mapped resource (with `(missing)` tracking for unassigned events).
- **Case Durations**: Searchable, sortable (`Original Order`, `Longest First`, `Shortest First`), paginated table of individual cases; double-click or click **Inspect Case** to open a case in **Cases**.
- **Case Variants**: Unique activity sequences ranked by frequency with case share and mean cycle time.
- **Available Attributes**: Detected columns, data types, non-null row counts, missing %, and unique counts.
- **Attribute Values**: Pick any column in the log and inspect a searchable frequency distribution table of its distinct values.

## 2. Process Map (DFG)

Explore a **Directly-Follows Graph** of the active log (or filtered sublog):

- **Frequency & Performance Overlays**: Switch between `Absolute Frequency`, `Case Frequency`, `Performance (Mean)`, `Performance (Median)`, `Performance (Min)`, `Performance (Max)`, and `Performance (Total)`.
- **Activities & Paths Sliders**: Adjust **Activities %** (`10–100%`) to project out rare activities (automatically merging paths through hidden steps and reporting how many cases were completely hidden) and **Paths %** (`5–100%`) to prune sparse edges without altering the active dataset.
- **Interactive Canvas & Export**: Scroll/pinch to zoom toward the cursor, click-drag to pan, switch `Left-to-Right (LR)` or `Top-to-Bottom (TB)` layouts, pick `Auto`, `Graphviz`, or `Built-in Layered` rendering, and export **PNG** or **SVG** maps.

## 3. Filter & Query + Filter Stack

Select a rule in the left context-aware sidebar (only fields needed for that rule appear) and click **Run Query**:

- **All Cases & Cycle Time**: Baseline summary across all cases.
- **Contains Activity** / **Does Not Contain Activity**: Case-level inclusion or exclusion with optional lifecycle filter.
- **Endpoint Activity (First / Last / Both)**: Match cases by starting activity, ending activity, or both together.
- **Repeated Activity** / **Repeated by Same Resource**: Find cases where an activity occurs at least *N* times (optionally executed by the same non-empty resource).
- **Eventually Follows (A -> B)**: Non-adjacent temporal ordering within traces, with occurrence evidence.
- **Date / Timeframe Filter**: Filter using **original log wall-clock timezone** (`original`) or `utc` across `events`, `cases_with_events`, `cases_starting`, or `cases_contained`.
- **Activity-to-Activity Duration (A -> B)** / **Case Duration Threshold**: Compare elapsed durations against a threshold in days (`<=`, `<`, `>=`, `>`).
- **Event Activity Filter**: Keep or exclude individual events matching an activity `prefix`, `contains`, `suffix`, or `exact` pattern.
- **Lifecycle Filter (Transitions)**: Keep only specified `lifecycle:transition` values (e.g., `complete`, `start`) and automatically list any activities that disappeared after filtering.
- **Attribute Filter (Numeric / Text)**: Filter any log column by inclusive numeric range (`min`/`max`), `equals`, or `contains` at either `case` or `event` scope.
- **Top-K Frequent Variants**: Retain all cases belonging to the top-*K* most frequent variants.

### Results, Stacks & Sublog Workflow

- **KPI Cards**: View Matched Cases, Total Cases, Percentage, **Filtered Events**, **Unique Activities**, Unique Variants, Mean Duration, and Median Duration.
- **Subtabs**: Browse **Matched Cases**, **Event Evidence**, **Batch Suite Summary** (for quick Ch. 11 presets), and the paginated **Filtered Event Log** preview.
- **Filter Stack & Export**: Click **Add to Stack** to append a rule to the reproducible filter pipeline (manageable via **Filter Stack (K)...** with **Move Up/Down**, **Save JSON...**, and **Load JSON...**), click **Use as Active Log** to promote the current result, or export `.xes` / `.xes.gz`, Summary CSV, or Cases CSV.

## 4. Cases

Drill down by selecting **Complete Log** or any ranked **Variant** in the left **Variants** pane, switch between **All Cases** and **Latest Analysis Cases**, search by Case ID, inspect the full ordered trace step-by-step (with timestamp tie-break preservation), and view highlighted rule evidence.

## 5. Discovery

- **Algorithms**: Discover Petri nets using **Alpha Miner**, **Heuristics Miner**, or **Inductive Miner**, or click **Compare All 3 Miners** for a side-by-side table showing Places, **Visible** and **Silent** transitions, Arcs, Soundness, Fitness, Precision, Generalization, and Simplicity.
- **Fast Eval & Cool Execution**: **Fast Eval (cooler)** is enabled by default with a `20s` per-metric timeout. Discovery still builds Petri nets from 100% of the active log, while quality evaluation shares a single TBR pass for fitness and generalization, samples up to `1,000` evenly spaced cases on large logs, skips precision automatically on unsound models, and uses `noise_threshold = 0.2` (IMf) for Inductive Miner comparisons. Background worker processes also run at lowered CPU priority. Uncheck **Fast Eval (cooler)** anytime if you want exact full-log evaluation on every trace.
- **Interactive Viewer & Export Menu**: Zoom with buttons or scroll wheel/trackpad, drag to pan, switch `Left-to-Right (LR)` or `Top-to-Bottom (TB)` layout, pick `Auto`, `PM4Py Graphviz`, or `Built-in Layered` rendering, and use **Export ▾** to save **PNG**, **SVG**, standard **PNML**, **Metrics CSV**, or a reproducible **Run Summary JSON**.

## 6. Headless CLI Verification (`scripts/inspect_log.py`)

Run core analytics, filter stacks, process maps, discovery, and exports from the terminal without launching the GUI:

```bash
python3 scripts/inspect_log.py path/to/log.xes.gz --stats --map --render-map map.png
python3 scripts/inspect_log.py path/to/log.xes.gz --filter-stack stack.json --discover inductive --noise 0.2 --evaluate --export-pnml model.pnml --export-json summary.json
```
