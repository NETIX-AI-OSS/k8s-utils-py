# API Behavior

This page documents the current public class behavior in `k8s_utils`.

## CRUD support matrix

| Resource | Class | Create | Read/List | Update | Delete | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Deployment | `Deployment` | Yes | No | Yes | Yes | Update uses replace API call. |
| ConfigMap | `ConfigMap` | Yes | No | Yes | Yes | Inline filename/content remains the default; no-arg calls serialize local `data`. |

## Deployment

Constructor:

```python
Deployment(app_name, namespace="default", sa_enabled=True, config_file=None)
```

Methods:

- `add_env_from(configmap_name)`: Appends ConfigMap reference to container env sources.
- `create(image, command, image_pull_secrets=None, image_pull_policy=None, env_vars=None, replicas=1, volume_name=None, volume_mount_path=None, volume_configmap_name=None, volume_configmap_key=None, volume_configmap_path=None)`:
  Creates a namespaced deployment with label selector `app=<app_name>`.
- `update(...)`: Replaces namespaced deployment with the same payload structure as `create`.
- `delete()`: Deletes deployment with foreground propagation and 5-second grace period.

Behavior notes:

- `delete()` catches `ApiException` 404 and logs warning instead of raising.
- Volume mount is configured only when all `volume_*` fields are provided.
- `image_pull_policy` defaults to empty string when omitted.
- `image_pull_secrets` is omitted entirely when not provided.

## ConfigMap

Constructor:

```python
ConfigMap(name, namespace="default", sa_enabled=True, config_file=None)
```

Methods:

- `upsert_key_binary(name, content)`: Base64-encodes binary `content` into local `self.data`.
- `upsert_key(name, content)`: Stores value in local `self.data`.
- `delete_key(name)`: Removes key from local `self.data`.
- `create(filename=None, content=None)`: Creates a namespaced ConfigMap. If inline args are provided, it keeps the original single-key behavior. If omitted, it serializes the full local `data` map.
- `update(filename=None, content=None)`: Patches a namespaced ConfigMap. If inline args are provided, it keeps the original single-key behavior. If omitted, it serializes the full local `data` map.
- `delete()`: Deletes namespaced ConfigMap.

Behavior notes:

- `filename` and `content` must be provided together when used inline.
- Inline calls do not mutate `self.data`; stateful no-arg calls use the current
  contents of `self.data`.
- `delete()` catches `ApiException` 404 and logs warning instead of raising.

## Operational notes

- `Deployment.update()` replaces the whole object, so the API server rejects it when an
  immutable field, such as the label selector, differs from the running Deployment.
- Cleanup order matters when finalizers or dependent resources are involved.

## Minimal RBAC and least-privilege checklist

- Scope access to required namespaces only.
- Grant only the verbs each class uses: `create`, `update` and `delete` on
  Deployments; `create`, `patch` and `delete` on ConfigMaps.
- Separate service accounts by automation purpose when feasible.
- Avoid broad cluster-wide roles for namespace-scoped jobs.
- Validate that delete/update verbs are explicitly intentional.
