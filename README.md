<p align="center">
  <img src="assets/pebble_logo.png" alt="pebble logo" width="220">
</p>

# Pebble — Process Mining Desktop App

A clean, general-purpose desktop process mining application built on **PM4Py** for analyzing any `.xes` or `.xes.gz` event log. Explore summary statistics and variants, filter cases and events by rules or attributes, inspect individual case traces, discover Petri nets, and compare process discovery algorithms side by side.

## Quick Start

1. Install dependencies (Python 3.10+):
   ```bash
   pip install -r requirements.txt
   ```
2. Launch **Pebble**:
   ```bash
   python3 main.py
   ```
3. Run tests:
   ```bash
   python3 -m pytest -v
   ```

## Documentation

- [User Guide](docs/user-guide.md) — Walkthrough of all views, filters, sublog chaining, discovery, model evaluation, and themes.
- [Architecture & Project Structure](docs/architecture.md) — Module layout, data flow, and design overview.
- [Testing Guide](docs/testing.md) — Automated test suite and coverage details.
