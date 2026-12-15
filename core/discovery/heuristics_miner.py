# concrete process miner using pm4py's Heuristics Miner

from core.discovery.base_miner import BaseProcessMiner


class HeuristicsProcessMiner(BaseProcessMiner):
    """discovers a petri net using pm4py.discover_petri_net_heuristics."""

    # constructor
    def __init__(
        self,
        dependency_threshold=0.5,
        and_threshold=0.65,
        loop_two_threshold=0.5,
    ):
        dep_val = float(dependency_threshold)
        and_val = float(and_threshold)
        loop_val = float(loop_two_threshold)

        for name, value in (
            ("dependency_threshold", dep_val),
            ("and_threshold", and_val),
            ("loop_two_threshold", loop_val),
        ):
            if value < 0.0 or value > 1.0:
                raise ValueError(f"{name} must be between 0.0 and 1.0.")

        # attributes
        self._dependency_threshold = dep_val
        self._and_threshold = and_val
        self._loop_two_threshold = loop_val

    # getters
    def get_name(self):
        return "Heuristics Miner"

    def get_dependency_threshold(self):
        return self._dependency_threshold

    def get_parameters(self):
        return {
            "dependency_threshold": self._dependency_threshold,
            "and_threshold": self._and_threshold,
            "loop_two_threshold": self._loop_two_threshold,
        }

    # methods
    def _run_discovery(self, dataframe, case_column, activity_column, timestamp_column):
        import pm4py

        return pm4py.discover_petri_net_heuristics(
            dataframe,
            dependency_threshold=self._dependency_threshold,
            and_threshold=self._and_threshold,
            loop_two_threshold=self._loop_two_threshold,
            activity_key=activity_column,
            timestamp_key=timestamp_column,
            case_id_key=case_column,
        )
