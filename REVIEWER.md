# Review guide: k8s-utils-py

## What this is
Small public Python library (`k8s_utils`) of thin wrappers over the official `kubernetes` client: `ConfigMap`, `Deployment`, `Service`, `Ingress` and `Pod`, each built on `BaseConfig` (in-cluster or kubeconfig auth). Two backend services use `Deployment` and `ConfigMap` to create, replace and delete their worker pods and the worker's `config.json` ConfigMap.
No tenant or auth logic lives here. The worst failures are a request body the kubernetes client rejects (the 37 release validates models), a changed label or name that orphans or cannot replace a running Deployment, and a delete that stops tolerating 404.

## Map
- `k8s_utils/base.py` `BaseConfig`: `sa_enabled` picks `load_incluster_config()` or `load_kube_config(config_file)`, then builds `apps_api`, `api`, `networking_api`
- `k8s_utils/deployment.py` `Deployment` (`__create_body__`, `__create_volume__`, `add_env_from`, `create`, `update` via replace, `delete`); `k8s_utils/configmap.py` `ConfigMap`; `k8s_utils/service.py`, `k8s_utils/ingress.py`, `k8s_utils/pod.py`
- `k8s_utils/__init__.py` public exports and `__version__`
- `tests/test_<module>.py` mock the API classes; `tests/test_api_boundary.py` drives the real API classes with only the urllib3 pool stubbed; `tests/integration/` needs a live cluster and `--k8s` (`conftest.py`)
- Release metadata: `pyproject.toml` `version`, `k8s_utils/__init__.py` `__version__`, `CHANGELOG.md`

## Invariants
- INV-1 Request bodies are built whole from typed `client.V1*` models with every field the API requires, or as plain dicts that contain only fields the Kubernetes schema defines (namespace inside `metadata`, never top level). Why: kubernetes 37 models are pydantic and reject a partial `V1Deployment` or an unknown key; 1.1.0 (PR #21) and 1.2.0 (PR #22) each fixed one such break that mocked tests missed. Check: a new or changed body has a case in `tests/test_api_boundary.py` asserting method, path and `kind`.
- INV-2 Code works on both kubernetes client majors in the CI matrix (36 and 37). Model attributes are read as attributes (`volume_mounts[0].mount_path`), not dict keys, and no API is used that exists in only one major. Why: `.github/workflows/ci.yml` runs the suite once per major and consumers sit on either. Check: `rg -n "\[\"[a-zA-Z]+\"\]" k8s_utils` finds no dict-style reads of client models.
- INV-3 Resource identity stays stable: a `Deployment` is named `app_name` with selector and pod label `{"app": app_name}`, a `Service` selects the same label, an `Ingress` is named `<app_name>-ingress`. Why: a Deployment's selector is immutable, so a changed label makes `update` (a full replace) fail for every running worker, and a renamed resource leaves the old one running. Check: `rg -n "labels=|selector|name=f" k8s_utils`.
- INV-4 Every `delete` treats `ApiException` 404 as success with a WARNING and re-raises anything else; `Deployment.delete` keeps `propagation_policy="Foreground"`. Why: consumer teardown calls `Deployment.delete()` then `ConfigMap.delete()` and must be idempotent; swallowing a 403 or 500 hides a failed teardown. Check: `rg -n "exc.status == 404|raise$" <changed file>`.
- INV-5 Public signatures stay backward compatible: class names, constructor keywords (`sa_enabled`, `config_file`, `namespace`), `Deployment.create`/`update` keywords, `add_env_from`, and `ConfigMap.create`/`update(filename=None, content=None)`. A removal or rename is a major bump. Why: consumers call these by keyword from worker reconciliation code. Check: `git diff <base> -- k8s_utils | rg "^-\s*def "`.
- INV-6 A release changes `version` in `pyproject.toml`, `__version__` in `k8s_utils/__init__.py` and the assertion in `tests/test_repo_policies.py` together, and adds a `## X.Y.Z: <date> (tag vX.Y)` CHANGELOG heading. Why: `test_public_package_exports` fails on a mismatch; tags are two-component (`v1.2`) while versions are three-component, and consumers pin the tag. Check: `rg -n "1\.[0-9]+\.[0-9]+" pyproject.toml k8s_utils/__init__.py tests/test_repo_policies.py`.
- INV-7 Nothing logs ConfigMap contents, env var values or kubeconfig data; log lines carry names and namespaces only. Why: worker ConfigMaps and env vars carry service credentials. Check: `rg -n "logger\.(info|debug|warning|error)" <changed file>`.

## Quality checks
- Q-1 A change to body construction is tested through the real API classes in `tests/test_api_boundary.py`, not only with `MagicMock` API objects; that gap is how both kubernetes 37 breaks shipped.
- Q-2 New optional parameters default to `None` and leave the serialized manifest unchanged when omitted.
- Q-3 `ruff check` and `ruff format --check` pass (line length 88); comments are one line.
- Q-4 Integration tests under `tests/integration/` carry the `k8s` marker and clean up the namespace they create.

## Cross-repo contracts
- data-service and stormbreaker_backend pin this repo as a git tag (`@v1.2`) and use `Deployment` (with `add_env_from`) and `ConfigMap` (`create`/`update` with `filename="config.json"`, `delete`) to run workers. Their worker label and name conventions follow INV-3.

## Verify
Precondition: `uv sync --group dev`.
- `uv run pytest` unit and API-boundary tests (integration tests are skipped without `--k8s`)
- `uv pip install "kubernetes~=36.0" && uv run --no-sync pytest tests/test_api_boundary.py` to check the other CI matrix major (the lock pins 37)
- `uv run ruff check . && uv run ruff format --check .`
- `uv run pytest --k8s tests/integration` only with a disposable cluster in the current kubeconfig

## Do not flag
- The dunder-style private methods (`__create_body__`, `__env_from_arr__`) and `image_pull_policy=""` when none is given: existing behaviour the serialized-manifest tests pin.
- The fixed nginx and cert-manager annotations and host pattern in `Ingress`: opinionated defaults of this library.
- `Pod.get_pods` returning `None` on `ApiException`.
- Root `__init__.py`, `example.py`, the reconstructed-history note in `CHANGELOG.md`, `uv.lock`.
