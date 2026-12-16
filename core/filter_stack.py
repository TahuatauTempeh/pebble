# composable, serializable filter stack for reproducible sublog pipelines
# lets users inspect, reorder, save (.json), and reload multi-step filter chains

import json
import os

from core.analyzers.preset_factory import AnalysisPresetFactory


class FilterStep:
    """encapsulates a single configured rule step within a FilterStack."""

    # constructor
    def __init__(self, rule_type, params=None, label=None):
        cleaned_rule = str(rule_type or "").strip()
        if not cleaned_rule:
            raise ValueError("FilterStep requires a non-empty rule_type.")

        cleaned_params = dict(params) if params else {}
        cleaned_params.pop("rule_type", None)

        # attributes
        self._rule_type = cleaned_rule
        self._params = cleaned_params
        self._label = str(label).strip() if label else self._build_default_label()

    # getters
    def get_rule_type(self):
        return self._rule_type

    def get_params(self):
        return dict(self._params)

    def get_label(self):
        return self._label

    # methods
    def build_analyzer(self):
        """instantiate the polymorphic BaseCaseAnalyzer represented by this step."""
        return AnalysisPresetFactory.build_analyzer(
            rule_type=self._rule_type,
            **dict(self._params),
        )

    def clone(self):
        return FilterStep(
            rule_type=self._rule_type,
            params=dict(self._params),
            label=self._label,
        )

    def to_dict(self):
        return {
            "rule_type": self._rule_type,
            "label": self._label,
            "params": dict(self._params),
        }

    @classmethod
    def from_dict(cls, payload):
        if not isinstance(payload, dict):
            raise ValueError("Filter step entry must be a JSON object.")
        if "rule_type" not in payload:
            raise ValueError("Filter step entry is missing 'rule_type'.")
        return cls(
            rule_type=payload["rule_type"],
            params=payload.get("params") or {},
            label=payload.get("label"),
        )

    def _build_default_label(self):
        details = []
        for key in ("activity_a", "activity_b", "attribute_name", "pattern", "lifecycle_values"):
            value = self._params.get(key)
            if value not in (None, "", "any"):
                details.append(str(value))
        if details:
            return f"{self._rule_type}: {', '.join(details)}"
        return self._rule_type


class FilterStack:
    """ordered list of FilterStep rules that can be edited, saved, and replayed."""

    SCHEMA_NAME = "pebble.filter_stack"
    SCHEMA_VERSION = 1

    # constructor
    def __init__(self, steps=None):
        # attributes
        self._steps = [step.clone() for step in steps] if steps else []

    # getters
    def get_steps(self):
        return list(self._steps)

    def get_step_count(self):
        return len(self._steps)

    def is_empty(self):
        return len(self._steps) == 0

    # methods
    def clone(self):
        return FilterStack(steps=self._steps)

    def add_step(self, step):
        if not isinstance(step, FilterStep):
            raise TypeError("step must be a FilterStep instance.")
        self._steps.append(step.clone())

    def remove_step(self, index):
        if 0 <= index < len(self._steps):
            return self._steps.pop(index)
        return None

    def move_up(self, index):
        if 1 <= index < len(self._steps):
            self._steps[index - 1], self._steps[index] = (
                self._steps[index],
                self._steps[index - 1],
            )
            return index - 1
        return index

    def move_down(self, index):
        if 0 <= index < len(self._steps) - 1:
            self._steps[index + 1], self._steps[index] = (
                self._steps[index],
                self._steps[index + 1],
            )
            return index + 1
        return index

    def clear(self):
        self._steps.clear()

    def apply_to_log(self, original_log, status_callback=None):
        """apply all filter steps sequentially from top to bottom on original_log."""
        if original_log is None:
            raise ValueError("No event log loaded.")
        if self.is_empty():
            return original_log, []

        current_log = original_log
        step_summaries = []
        total_steps = len(self._steps)

        for idx, step in enumerate(self._steps, start=1):
            if status_callback is not None:
                status_callback(f"Applying filter {idx}/{total_steps}: {step.get_label()}...")

            before_cases = current_log.get_total_cases()
            before_events = current_log.get_total_events()

            analyzer = step.build_analyzer()
            result = analyzer.run(current_log)
            next_log = analyzer.build_sublog(current_log, result)

            step_summaries.append({
                "step_index": idx,
                "rule_type": step.get_rule_type(),
                "label": step.get_label(),
                "before_cases": before_cases,
                "after_cases": next_log.get_total_cases(),
                "before_events": before_events,
                "after_events": next_log.get_total_events(),
            })
            current_log = next_log

        return current_log, step_summaries

    def to_json_dict(self):
        return {
            "schema": self.SCHEMA_NAME,
            "version": self.SCHEMA_VERSION,
            "steps": [step.to_dict() for step in self._steps],
        }

    @classmethod
    def from_json_dict(cls, payload):
        if not isinstance(payload, dict):
            raise ValueError("Filter stack JSON must be an object.")
        steps_raw = payload.get("steps")
        if not isinstance(steps_raw, list):
            raise ValueError("Filter stack JSON must contain a 'steps' list.")
        steps = [FilterStep.from_dict(item) for item in steps_raw]
        return cls(steps=steps)

    def save_to_file(self, output_path):
        if not output_path:
            raise ValueError("Output file path cannot be empty.")
        parent_dir = os.path.dirname(os.path.abspath(output_path))
        if parent_dir and not os.path.exists(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as handle:
            json.dump(self.to_json_dict(), handle, indent=2)
        return output_path

    @classmethod
    def load_from_file(cls, input_path):
        if not input_path or not os.path.exists(input_path):
            raise FileNotFoundError(f"Filter stack file not found: {input_path}")
        with open(input_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return cls.from_json_dict(payload)
