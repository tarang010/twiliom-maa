"""Writes a readable summary of one run from the stored records."""
import json
import sqlite3
from contextlib import closing


def _query(database, sql, args):
    with closing(sqlite3.connect(database)) as db:
        return db.execute(sql, args).fetchall()


def write_report(control, run_id, results):
    """results is {task id: final status}, as returned by execute()."""
    state = control.root / "local_state"
    lines = [f"# Run {run_id}", ""]

    for name, status in results.items():
        task_id = f"{run_id}-{name}"
        attempts = _query(
            state / "tasks.db",
            "SELECT COUNT(*) FROM history WHERE task_id = ? AND status = 'RUNNING'",
            (task_id,),
        )[0][0]
        lines += [f"## {name}: {status}", "", f"Attempts: {attempts}", ""]
        if status == "COMPLETED":
            lines += [f"- `{path}` sha256 `{digest}`"
                      for path, digest in control.artifacts.files(task_id)]
            lines.append("")

    refused = []
    for (body,) in _query(state / "audit.db", "SELECT body FROM events ORDER BY id", ()):
        event = json.loads(body)
        request = event["request"]
        ours = request["task_id"].startswith(f"{run_id}-")
        if ours and not event["decision"]["allowed"]:
            refused.append(f"- {request['agent_id']} {request['action']} "
                           f"`{request['resource']}`")

    intact = "yes" if control.ledger.verify() else "NO"
    lines += ["## Refused actions", "", *(refused or ["None recorded."]), "",
              f"Audit ledger intact: {intact}", ""]

    control.reports.mkdir(exist_ok=True)
    report = control.reports / f"{run_id}.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    return report