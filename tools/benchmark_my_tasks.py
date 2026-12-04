"""Compare the first My tasks layout with the same four tasks on either checkout."""

import argparse
import json
import platform
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter
from zipfile import ZipFile


def sample_tasks() -> list[dict]:
    return [
        {
            "task_id": number, "user_id": 1, "title": title, "description": "",
            "created_at": "2026-12-01T12:00:00Z", "expires_at": None, "is_completed": number == 4,
            "is_deleted": False, "is_hidden": False, "is_pinned": number == 1, "reminder": None,
            "subtasks": [
                {"subtask_id": 1, "title": "Outline the presentation", "description": "Cover the main features.",
                 "is_completed": False, "reminder": None}
            ] if number == 2 else [],
        }
        for number, title in enumerate(("Check project requirements", "Prepare project demo",
                                        "Review the final report", "Send the group an update"), 1)
    ]


def measure(project: Path) -> dict:
    sys.path.insert(0, str(project))
    from desktop.app import TaskBuddyApp
    from desktop.task_dates import TaskDates

    class BenchmarkApp(TaskBuddyApp):
        def submit(self, action, on_success, message, on_error=None):
            return False

        def load_tasks(self, message=""):
            pass

        def report_callback_exception(self, exc_type, error, traceback):
            raise error.with_traceback(traceback)

    app = BenchmarkApp("http://127.0.0.1:9")
    app.task_dates = TaskDates(None)
    app.geometry("1060x740")
    app.update()
    app.user = {"user_id": 1, "username": "planner_demo"}
    tasks = sample_tasks()
    try:
        start = perf_counter()
        app.show_tasks()
        app.update()
        shell = perf_counter()
        app.checklist.render(tasks, "active", "")
        returned = perf_counter()
        app.update()
        settled = perf_counter()
        return {
            "shell": (shell - start) * 1000,
            "checklist_callback": (returned - shell) * 1000,
            "checklist_layout": (settled - shell) * 1000,
            "total": (settled - start) * 1000,
        }
    finally:
        app.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, help="Path to a baseline checkout; defaults to commit 15c8cab")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(measure(args.worker.resolve())))
        return
    if args.runs < 1:
        parser.error("--runs must be at least 1")

    script = Path(__file__).resolve()
    project = script.parents[1]
    with tempfile.TemporaryDirectory(prefix="taskbuddy-benchmark-") as temporary:
        if args.before:
            baseline = args.before.resolve()
        else:
            baseline = Path(temporary)
            archive = baseline / "baseline.zip"
            subprocess.run(["git", "archive", "--format=zip", "-o", str(archive), "15c8cab"],
                           cwd=project, check=True)
            with ZipFile(archive) as files:
                files.extractall(baseline)
        results = {"before": [], "after": []}
        for _ in range(args.runs):
            for name, checkout in (("before", baseline), ("after", project)):
                output = subprocess.check_output(
                    [sys.executable, str(script), "--worker", str(checkout)], cwd=checkout, text=True, timeout=60
                )
                results[name].append(json.loads(output))
        print(f"{platform.system()} Tk, {args.runs} runs per checkout, median milliseconds (API excluded)")
        print(f"{'Stage':<28}{'Before':>12}{'After':>12}")
        for name in ("shell", "checklist_callback", "checklist_layout", "total"):
            before, after = (statistics.median(run[name] for run in results[key]) for key in ("before", "after"))
            print(f"{name.replace('_', ' '):<28}{before:>12.1f}{after:>12.1f}")


if __name__ == "__main__":
    main()
