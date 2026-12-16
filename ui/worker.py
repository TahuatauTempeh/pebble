# runs lightweight tasks in background threads and heavy CPU/PM4Py tasks
# in separate spawned processes so the tkinter GUI stays 100% responsive and cancellable

import multiprocessing
import os
import queue
import threading


def _process_entry_point(result_queue, worker_fn, args):
    """top-level entrypoint executed inside the spawned child process."""
    try:
        os.nice(10)
    except (AttributeError, OSError):
        pass

    def send_status(message):
        try:
            result_queue.put(("status", str(message)))
        except Exception:
            pass

    try:
        result = worker_fn(send_status, *args)
    except Exception as error:
        result_queue.put(("error", str(error)))
    else:
        result_queue.put(("ok", result))


class BackgroundTaskRunner:
    """executes lightweight I/O or pandas tasks off the tkinter main thread."""

    # constructor
    def __init__(self, root_widget):
        # attributes
        self._root = root_widget
        self._is_busy = False

    # getters
    def is_busy(self):
        return self._is_busy

    # methods
    def run_task(
        self,
        task_function,
        on_success=None,
        on_error=None,
        on_status=None,
        on_finally=None,
    ):
        """launch task_function(status_callback) on a daemon worker thread."""
        if self._is_busy:
            if on_status is not None:
                on_status("Another operation is currently running. Please wait...")
            return False

        self._is_busy = True

        def thread_safe_status(message):
            if on_status is not None:
                self._root.after(0, lambda msg=message: on_status(msg))

        def worker():
            try:
                result = task_function(thread_safe_status)
            except Exception as error:
                captured_error = error
                self._root.after(
                    0,
                    lambda: self._finish_with_error(
                        captured_error, on_error, on_finally
                    ),
                )
            else:
                self._root.after(
                    0,
                    lambda: self._finish_with_success(
                        result, on_success, on_finally
                    ),
                )

        worker_thread = threading.Thread(target=worker, daemon=True)
        worker_thread.start()
        return True

    def _finish_with_success(self, result, on_success, on_finally):
        self._is_busy = False
        try:
            if on_success is not None:
                on_success(result)
        finally:
            if on_finally is not None:
                on_finally()

    def _finish_with_error(self, error, on_error, on_finally):
        self._is_busy = False
        try:
            if on_error is not None:
                on_error(error)
        finally:
            if on_finally is not None:
                on_finally()


class ProcessTaskRunner:
    """executes heavy CPU/PM4Py functions in a spawned child process with cancellation."""

    # constructor
    def __init__(self, root_widget):
        # attributes
        self._root = root_widget
        self._ctx = multiprocessing.get_context("spawn")
        self._is_busy = False
        self._cancelled = False
        self._process = None
        self._queue = None
        self._poll_job = None
        self._callbacks = {}

    # getters
    def is_busy(self):
        return self._is_busy

    # methods
    def run_task(
        self,
        worker_fn,
        args=(),
        on_success=None,
        on_error=None,
        on_status=None,
        on_cancelled=None,
        on_finally=None,
    ):
        """spawn a child process running worker_fn(status_cb, *args) and poll non-blockingly."""
        if self._is_busy:
            if on_status is not None:
                on_status("Another process mining operation is running. Please wait or Cancel.")
            return False

        self._is_busy = True
        self._cancelled = False
        self._callbacks = {
            "success": on_success,
            "error": on_error,
            "status": on_status,
            "cancelled": on_cancelled,
            "finally": on_finally,
        }

        self._queue = self._ctx.Queue()
        self._process = self._ctx.Process(
            target=_process_entry_point,
            args=(self._queue, worker_fn, args),
            daemon=True,
        )
        self._process.start()
        self._poll_job = self._root.after(80, self._poll_queue)
        return True

    def cancel(self):
        """terminate the active child process and reset runner state cleanly."""
        if not self._is_busy:
            return

        self._cancelled = True
        if self._poll_job is not None:
            try:
                self._root.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None

        process = self._process
        self._cleanup_process(terminate=True)
        callbacks = self._callbacks
        self._callbacks = {}
        self._is_busy = False

        try:
            if callbacks.get("cancelled") is not None:
                callbacks["cancelled"]()
        finally:
            if callbacks.get("finally") is not None:
                callbacks["finally"]()

        # ensure zombie process is reaped
        if process is not None and process.is_alive():
            try:
                process.kill()
            except Exception:
                pass

    def _poll_queue(self):
        self._poll_job = None
        if not self._is_busy or self._cancelled:
            return

        terminal_event = None
        if self._queue is not None:
            while True:
                try:
                    kind, payload = self._queue.get_nowait()
                except queue.Empty:
                    break
                except Exception:
                    break

                if kind == "status":
                    status_cb = self._callbacks.get("status")
                    if status_cb is not None:
                        status_cb(payload)
                elif kind in ("ok", "error"):
                    terminal_event = (kind, payload)
                    break

        if terminal_event is not None:
            kind, payload = terminal_event
            self._finish_from_terminal_event(kind, payload)
            return

        # detect unexpected worker crash (e.g., OS kill / OOM)
        if self._process is not None and not self._process.is_alive():
            exit_code = self._process.exitcode
            self._finish_from_terminal_event(
                "error",
                f"Worker process terminated unexpectedly (exit code {exit_code}).",
            )
            return

        self._poll_job = self._root.after(80, self._poll_queue)

    def _finish_from_terminal_event(self, kind, payload):
        self._cleanup_process(terminate=False)
        callbacks = self._callbacks
        self._callbacks = {}
        self._is_busy = False

        try:
            if kind == "ok":
                if callbacks.get("success") is not None:
                    callbacks["success"](payload)
            else:
                if callbacks.get("error") is not None:
                    callbacks["error"](RuntimeError(payload))
        finally:
            if callbacks.get("finally") is not None:
                callbacks["finally"]()

    def _cleanup_process(self, terminate):
        if self._process is not None:
            if terminate and self._process.is_alive():
                try:
                    self._process.terminate()
                except Exception:
                    pass
            try:
                self._process.join(timeout=1.0)
            except Exception:
                pass
            self._process = None

        if self._queue is not None:
            # drain remaining items before closing queue to avoid pipe deadlock
            while True:
                try:
                    self._queue.get_nowait()
                except Exception:
                    break
            try:
                self._queue.close()
                self._queue.cancel_join_thread()
            except Exception:
                pass
            self._queue = None
