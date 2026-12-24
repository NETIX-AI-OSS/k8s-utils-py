# AGENTS.md

Guidance for coding agents and people working in this repository.

## What this is

Small Python library (`k8s_utils`) of wrappers over the official `kubernetes` client: `ConfigMap`,
`Deployment`, `Service`, `Ingress` and `Pod`. Backend services pin a git tag and use it to run
worker pods. A bad request body stops workers from deploying; a changed name or label strands the
ones already running.

## Before you change anything

Read `REVIEWER.md`: it holds the rules a reviewer applies here. Treat every `INV-n` as a
constraint.
Class behaviour is described in `docs/api-behavior.md`.

## Commands

- `uv sync --group dev` installs dependencies.
- `uv run pytest tests/test_api_boundary.py` checks the real client classes with only HTTP stubbed;
  `uv run pytest` runs all tests that need no cluster.
- `uv run ruff check . && uv run ruff format --check .` lints and checks formatting.
- `uv pip install "kubernetes~=36.0" && uv run --no-sync pytest` checks the other client major that
  CI covers (the lock file has 37).

## Delivery workflow

- Read `REVIEWER.md` before changing anything: it holds the rules a reviewer applies here.
- Every pull request body has three sections: Summary (what changed and why), Evidence (output
  from running something, not reasoning) and Merge danger (can it be undone by reverting, and
  who is affected if it is wrong).
- This repository is public. Put no customer name, host name, internal repository name or
  internal reasoning in code, commits, issues or pull requests.
- Automated agents never merge, enable auto-merge, push to the default branch or create
  release tags.

## Traps

- `uv run pytest --k8s` creates and deletes namespaces in whatever cluster the current kubeconfig
  points at. Do not run it unless that cluster is disposable.
- Tests that mock the API classes miss request bodies the client rejects. Put body changes in
  `tests/test_api_boundary.py`.
- A Deployment's selector is immutable, so changing the `app` label makes `update` fail for every
  running worker.
- Release tags have two parts (`v1.3`) and package versions three (`1.3.0`). The version is in
  `pyproject.toml`, `k8s_utils/__init__.py` and `tests/test_repo_policies.py`.
- CI sets up Python 3.12, but the package requires 3.14 or newer (`requires-python`).
