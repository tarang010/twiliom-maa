# MAA

A multi-agent platform built by Twiliom. This is an early prototype: the
workers are scripted, and no model is used yet.

## Requirements

Python 3.12 or newer, on Windows or Ubuntu. No third-party packages.

## Run (use `python3` on Ubuntu)

    python -m unittest discover -s tests -t . -v
    python -m scripts.run_plan examples/calculator/plan.json
    python -m apps.maa_dashboard.server   # local GUI, opens a browser tab
    python -m apps.maa_tracker.server     # project checklist, opens a browser tab
    python -m engines.sandbox on      # emergency stop (off to release)

## Layout

- `engines/` kernel, identity, audit, state, sandbox, artifacts, control
- `agents/` worker interface and scripted workers
- `apps/maa_dashboard/` local web GUI: quick-start idea box, live progress
  log, and an advanced multi-task plan builder
- `apps/maa_tracker/` local web checklist of build checkpoints (secure seed,
  control plane, data collection, model making, etc.). Checking every
  sub-item under a checkpoint automatically checks the checkpoint itself.
- `Model_Wise_data/` one folder per model family (language understanding,
  code generation, etc.), for the raw/collected training data for that
  model. Tracked in git as empty folders only; the data itself is ignored.
- `policies/` role permissions
- `examples/` sample plans

## Known limits

- The sandbox is not full isolation. Run only code you trust.
- Plans, agents and tokens are held in memory and are lost on restart.
- The audit ledger detects simple edits, not a rewrite of the whole chain.
- The dashboard's "Quick start" idea box does not actually plan from free
  text: there is no trained model yet, so it records your idea and then runs
  the one fixed demo plan (`add(a, b)` + docs) the scripted workers know.