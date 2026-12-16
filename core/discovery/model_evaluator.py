# evaluates correctness (soundness) and the four quality dimensions via pm4py built-ins
# uses a slim 3-column dataframe converted once to a PM4Py EventLog for lower memory & higher speed
# includes a configurable per-metric timeout so slow/unbounded nets report N/A instead of hanging

from contextlib import contextmanager
import signal
import threading
import warnings

from models.discovery_result import QualityMetrics, SoundnessResult


@contextmanager
def _metric_timeout(timeout_seconds):
    """raise TimeoutError if a single PM4Py metric call exceeds timeout_seconds."""
    if (
        timeout_seconds is None
        or int(timeout_seconds) <= 0
        or not hasattr(signal, "SIGALRM")
        or threading.current_thread() is not threading.main_thread()
    ):
        yield
        return

    seconds = int(timeout_seconds)

    def _on_alarm(_signum, _frame):
        raise TimeoutError(f"Timed out after {seconds}s")

    previous_handler = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, _on_alarm)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous_handler)


class PetriNetEvaluator:
    """runs pm4py soundness and quality metric evaluations on a discovered petri net."""

    # methods
    def check_soundness(self, discovery_result, status_callback=None, timeout_seconds=45):
        """run pm4py.check_soundness and safely unpack boolean status and diagnostics."""
        import pm4py

        timeout_hint = f" (timeout {int(timeout_seconds)}s)" if timeout_seconds and int(timeout_seconds) > 0 else ""
        self._report(status_callback, f"Checking Petri net soundness with PM4Py{timeout_hint}...")
        petri_net = discovery_result.get_petri_net()
        initial_marking = discovery_result.get_initial_marking()
        final_marking = discovery_result.get_final_marking()

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                with _metric_timeout(timeout_seconds):
                    raw_result = pm4py.check_soundness(
                        petri_net,
                        initial_marking,
                        final_marking,
                    )

            # some pm4py versions return (bool, diagnostics_dict); unpack carefully
            if isinstance(raw_result, tuple):
                is_sound = bool(raw_result[0])
                diagnostics_dict = raw_result[1] if len(raw_result) > 1 else {}
            else:
                is_sound = bool(raw_result)
                diagnostics_dict = {}

            diagnostics_list = self._extract_diagnostics(diagnostics_dict)
            status_label = "Sound" if is_sound else "Not Sound"

            soundness_result = SoundnessResult(
                status_label=status_label,
                is_sound=is_sound,
                diagnostics=diagnostics_list,
            )
        except Exception as error:
            soundness_result = SoundnessResult(
                status_label="N/A",
                is_sound=None,
                diagnostics=[],
                error_message=str(error),
            )

        discovery_result.set_soundness_result(soundness_result)
        return soundness_result

    def prepare_pm4py_event_log(self, slim_df, case_column, activity_column, timestamp_column):
        """convert a slim 3-column DataFrame into a PM4Py EventLog once for repeated replay."""
        import pm4py
        from pm4py.util import constants as pm4py_constants

        pm4py_constants.SHOW_PROGRESS_BAR = False
        try:
            return pm4py.convert_to_event_log(
                slim_df,
                case_id_key=case_column,
            )
        except Exception:
            return slim_df

    @staticmethod
    def sample_slim_df_for_eval(slim_df, case_column, max_cases=1000):
        """deterministically sample evenly spaced full cases when a log exceeds max_cases."""
        if slim_df is None or slim_df.empty or max_cases is None or int(max_cases) <= 0:
            total = int(slim_df[case_column].nunique()) if slim_df is not None and not slim_df.empty else 0
            return slim_df, total, total

        max_count = int(max_cases)
        unique_cases = slim_df[case_column].drop_duplicates().tolist()
        total_cases = len(unique_cases)
        if total_cases <= max_count:
            return slim_df, total_cases, total_cases

        sampled_ids = [
            unique_cases[int(i * total_cases / max_count)]
            for i in range(max_count)
        ]
        sampled_set = set(sampled_ids)
        sampled_df = slim_df[slim_df[case_column].isin(sampled_set)].copy().reset_index(drop=True)
        return sampled_df, len(sampled_set), total_cases

    def evaluate_quality(
        self,
        event_log,
        discovery_result,
        status_callback=None,
        timeout_seconds=45,
        skip_precision_if_unsound=False,
        eval_max_cases=None,
    ):
        """compute fitness, precision, generalization, and simplicity with pm4py defaults."""
        slim_df = event_log.get_slim_dataframe()
        return self.evaluate_quality_on_slim_df(
            slim_df=slim_df,
            case_column=event_log.get_case_column(),
            activity_column=event_log.get_activity_column(),
            timestamp_column=event_log.get_timestamp_column(),
            discovery_result=discovery_result,
            status_callback=status_callback,
            timeout_seconds=timeout_seconds,
            skip_precision_if_unsound=skip_precision_if_unsound,
            eval_max_cases=eval_max_cases,
        )

    def evaluate_quality_on_slim_df(
        self,
        slim_df,
        case_column,
        activity_column,
        timestamp_column,
        discovery_result,
        status_callback=None,
        pm4py_event_log=None,
        timeout_seconds=45,
        skip_precision_if_unsound=False,
        eval_max_cases=None,
    ):
        """evaluate quality metrics using a slim DataFrame or pre-converted PM4Py EventLog."""
        import pm4py
        from pm4py.util import constants as pm4py_constants

        pm4py_constants.SHOW_PROGRESS_BAR = False
        timeout_hint = f" (timeout {int(timeout_seconds)}s)" if timeout_seconds and int(timeout_seconds) > 0 else ""

        eval_sample_note = None
        if pm4py_event_log is None:
            target_eval_df = slim_df
            if eval_max_cases is not None and int(eval_max_cases) > 0:
                target_eval_df, sampled_cnt, total_cnt = self.sample_slim_df_for_eval(
                    slim_df, case_column, max_cases=int(eval_max_cases)
                )
                if sampled_cnt < total_cnt:
                    eval_sample_note = (
                        f"Fast Eval evaluated fitness/precision/generalization on "
                        f"{sampled_cnt:,} evenly spaced cases (out of {total_cnt:,})."
                    )
                    self._report(
                        status_callback,
                        f"Preparing compact EventLog (Fast Eval sample: {sampled_cnt:,} / {total_cnt:,} cases)...",
                    )
                else:
                    self._report(status_callback, "Preparing compact EventLog for replay...")
            else:
                self._report(status_callback, "Preparing compact EventLog for replay...")

            eval_log = self.prepare_pm4py_event_log(
                slim_df=target_eval_df,
                case_column=case_column,
                activity_column=activity_column,
                timestamp_column=timestamp_column,
            )
        else:
            eval_log = pm4py_event_log

        petri_net = discovery_result.get_petri_net()
        initial_marking = discovery_result.get_initial_marking()
        final_marking = discovery_result.get_final_marking()

        fitness_value = None
        fitness_details = {}
        precision_value = None
        generalization_value = None
        simplicity_value = None
        errors = {}

        # 1 & 2. fitness + generalization via a single token-based replay pass
        (
            fitness_value,
            fitness_details,
            generalization_value,
        ) = self._evaluate_fitness_and_generalization(
            eval_log=eval_log,
            petri_net=petri_net,
            initial_marking=initial_marking,
            final_marking=final_marking,
            activity_column=activity_column,
            timestamp_column=timestamp_column,
            case_column=case_column,
            status_callback=status_callback,
            timeout_hint=timeout_hint,
            timeout_seconds=timeout_seconds,
            errors=errors,
        )

        # 3. precision (token-based replay; optionally skipped on unsound nets in Fast Eval)
        soundness_res = discovery_result.get_soundness_result()
        if (
            skip_precision_if_unsound
            and soundness_res is not None
            and soundness_res.get_is_sound() is False
        ):
            self._report(status_callback, "Skipping precision on unsound net (Fast Eval)...")
            errors["precision"] = "Skipped (unsound net — Fast Eval)"
        else:
            self._report(status_callback, f"Evaluating precision (token-based replay){timeout_hint}...")
            try:
                with _metric_timeout(timeout_seconds):
                    precision_output = pm4py.precision_token_based_replay(
                        eval_log,
                        petri_net,
                        initial_marking,
                        final_marking,
                        activity_key=activity_column,
                        timestamp_key=timestamp_column,
                        case_id_key=case_column,
                    )
                precision_value = float(precision_output)
            except Exception as error:
                errors["precision"] = str(error)

        # 4. simplicity
        self._report(status_callback, f"Evaluating simplicity{timeout_hint}...")
        try:
            with _metric_timeout(timeout_seconds):
                simplicity_output = pm4py.simplicity_petri_net(
                    petri_net,
                    initial_marking,
                    final_marking,
                )
            simplicity_value = float(simplicity_output)
        except Exception as error:
            errors["simplicity"] = str(error)

        if eval_sample_note:
            fitness_details = dict(fitness_details)
            fitness_details["eval_sample_note"] = eval_sample_note

        quality_metrics = QualityMetrics(
            fitness=fitness_value,
            precision=precision_value,
            generalization=generalization_value,
            simplicity=simplicity_value,
            fitness_details=fitness_details,
            errors=errors,
        )
        discovery_result.set_quality_metrics(quality_metrics)
        return quality_metrics

    def _evaluate_fitness_and_generalization(
        self,
        eval_log,
        petri_net,
        initial_marking,
        final_marking,
        activity_column,
        timestamp_column,
        case_column,
        status_callback,
        timeout_hint,
        timeout_seconds,
        errors,
    ):
        """compute fitness and generalization from one TBR replay pass, with fallback."""
        import pm4py

        fitness_value = None
        fitness_details = {}
        generalization_value = None

        try:
            from pm4py.algo.conformance.tokenreplay import algorithm as token_replay
            from pm4py.algo.conformance.tokenreplay.variants import token_replay as tbr_variant
            from pm4py.algo.evaluation.generalization.variants import token_based as gen_tbr
            from pm4py.algo.evaluation.replay_fitness.variants import token_replay as rf_tbr

            tbr_params = {
                tbr_variant.Parameters.ACTIVITY_KEY: activity_column,
                tbr_variant.Parameters.CONSIDER_REMAINING_IN_FITNESS: True,
                tbr_variant.Parameters.SHOW_PROGRESS_BAR: False,
                tbr_variant.Parameters.CASE_ID_KEY: case_column,
            }
            self._report(
                status_callback,
                f"Evaluating fitness & generalization (single-pass TBR){timeout_hint}...",
            )
            with _metric_timeout(timeout_seconds):
                aligned_traces = token_replay.apply(
                    eval_log,
                    petri_net,
                    initial_marking,
                    final_marking,
                    parameters=tbr_params,
                )
                fitness_output = rf_tbr.evaluate(aligned_traces)
                generalization_value = float(
                    gen_tbr.get_generalization(petri_net, aligned_traces)
                )

            if isinstance(fitness_output, dict) and "log_fitness" in fitness_output:
                fitness_value = float(fitness_output["log_fitness"])
                fitness_details = dict(fitness_output)
            else:
                fitness_value = float(fitness_output)
            return fitness_value, fitness_details, generalization_value
        except ImportError:
            pass
        except Exception as error:
            errors["fitness"] = str(error)
            errors["generalization"] = str(error)
            return fitness_value, fitness_details, generalization_value

        # fallback if internal PM4Py modules are unavailable
        self._report(status_callback, f"Evaluating fitness (token-based replay){timeout_hint}...")
        try:
            with _metric_timeout(timeout_seconds):
                fitness_output = pm4py.fitness_token_based_replay(
                    eval_log,
                    petri_net,
                    initial_marking,
                    final_marking,
                    activity_key=activity_column,
                    timestamp_key=timestamp_column,
                    case_id_key=case_column,
                )
            if isinstance(fitness_output, dict) and "log_fitness" in fitness_output:
                fitness_value = float(fitness_output["log_fitness"])
                fitness_details = dict(fitness_output)
            else:
                fitness_value = float(fitness_output)
        except Exception as error:
            errors["fitness"] = str(error)

        self._report(status_callback, f"Evaluating generalization (TBR){timeout_hint}...")
        try:
            with _metric_timeout(timeout_seconds):
                generalization_output = pm4py.generalization_tbr(
                    eval_log,
                    petri_net,
                    initial_marking,
                    final_marking,
                    activity_key=activity_column,
                    timestamp_key=timestamp_column,
                    case_id_key=case_column,
                )
            generalization_value = float(generalization_output)
        except Exception as error:
            errors["generalization"] = str(error)

        return fitness_value, fitness_details, generalization_value

    @staticmethod
    def _extract_diagnostics(diagnostics_dict):
        """pull readable diagnostic strings from pm4py's soundness diagnostics dictionary."""
        if not isinstance(diagnostics_dict, dict):
            return []

        messages = []
        for key, value in diagnostics_dict.items():
            key_name = getattr(key, "value", str(key))
            if key_name == "diagnostic_messages" and isinstance(value, (list, tuple)):
                for item in value:
                    messages.append(str(item))
            elif key_name == "dead_tasks" and value:
                dead_names = [str(task) for task in value]
                messages.append(f"Dead tasks ({len(dead_names)}): {', '.join(dead_names[:8])}")
            elif key_name == "uncovered_places_s_component" and value:
                uncovered = [str(place) for place in value]
                messages.append(
                    f"Uncovered places ({len(uncovered)}): {', '.join(uncovered[:8])}"
                )

        return messages

    @staticmethod
    def _report(status_callback, message):
        if status_callback is not None:
            status_callback(message)
