# abstract base class for pm4py process discovery algorithms

from abc import ABC, abstractmethod
import time

from models.discovery_result import DiscoveryResult


class BaseProcessMiner(ABC):
    """abstract base class providing a unified discovery workflow across miners."""

    # getters
    @abstractmethod
    def get_name(self):
        """return the display name of the discovery algorithm."""

    @abstractmethod
    def get_parameters(self):
        """return a dictionary of parameters passed to the algorithm."""

    # methods
    def discover(self, event_log):
        """run process discovery on event_log and return a DiscoveryResult."""
        if event_log is None:
            raise ValueError("No event log loaded for process discovery.")

        import pm4py
        from pm4py.util import constants as pm4py_constants

        pm4py_constants.SHOW_PROGRESS_BAR = False
        dataframe = event_log.get_slim_dataframe()
        case_column = event_log.get_case_column()
        activity_column = event_log.get_activity_column()
        timestamp_column = event_log.get_timestamp_column()

        # measure discovery duration only (excluding import and visualization)
        start_clock = time.perf_counter()
        petri_net, initial_marking, final_marking = self._run_discovery(
            dataframe=dataframe,
            case_column=case_column,
            activity_column=activity_column,
            timestamp_column=timestamp_column,
        )
        discovery_seconds = time.perf_counter() - start_clock

        return DiscoveryResult(
            algorithm_name=self.get_name(),
            parameters=self.get_parameters(),
            petri_net=petri_net,
            initial_marking=initial_marking,
            final_marking=final_marking,
            evaluated_cases=event_log.get_total_cases(),
            evaluated_events=event_log.get_total_events(),
            discovery_seconds=discovery_seconds,
            pm4py_version=getattr(pm4py, "__version__", "unknown"),
            dataset_label=event_log.get_file_name(),
        )

    @abstractmethod
    def _run_discovery(self, dataframe, case_column, activity_column, timestamp_column):
        """call the specific pm4py discovery function and return (net, im, fm)."""
