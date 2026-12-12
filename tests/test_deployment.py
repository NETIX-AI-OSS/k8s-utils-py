import logging

import pytest
from kubernetes.client import ApiClient, ApiException, V1ResourceRequirements

from k8s_utils import Deployment
from tests.conftest import make_api_exception, make_resource

FULL_VOLUME_KWARGS = {
    "volume_name": "data-vol",
    "volume_mount_path": "/etc/config",
    "volume_configmap_name": "my-cm",
    "volume_configmap_key": "app.conf",
    "volume_configmap_path": "app.conf",
}


class TestDeploymentManifests:
    @pytest.mark.parametrize(
        ("method_name", "api_method_name", "passes_name"),
        [
            ("create", "create_namespaced_deployment", False),
            ("update", "replace_namespaced_deployment", True),
        ],
    )
    def test_full_manifest_wire_format_and_api_routing(
        self, deployment, mock_apps_api, method_name, api_method_name, passes_name
    ):
        deployment.add_env_from("cm-1")
        deployment.add_env_from("cm-2")
        getattr(deployment, method_name)(
            image="nginx:latest",
            command=["/bin/sh"],
            image_pull_secrets="regcred",
            image_pull_policy="Always",
            env_vars={"FOO": "bar", "BAZ": "qux"},
            replicas=2,
            **FULL_VOLUME_KWARGS,
        )

        api_fn = getattr(mock_apps_api, api_method_name)
        api_fn.assert_called_once()
        call_kwargs = api_fn.call_args.kwargs
        assert call_kwargs["namespace"] == "test-ns"
        if passes_name:
            assert call_kwargs["name"] == "test-app"

        assert ApiClient().sanitize_for_serialization(call_kwargs["body"]) == {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "metadata": {
                "labels": {"app": "test-app"},
                "name": "test-app",
                "namespace": "test-ns",
            },
            "spec": {
                "replicas": 2,
                "selector": {"matchLabels": {"app": "test-app"}},
                "template": {
                    "metadata": {"labels": {"app": "test-app"}},
                    "spec": {
                        "containers": [
                            {
                                "command": ["/bin/sh"],
                                "env": [
                                    {"name": "FOO", "value": "bar"},
                                    {"name": "BAZ", "value": "qux"},
                                ],
                                "envFrom": [
                                    {"configMapRef": {"name": "cm-1"}},
                                    {"configMapRef": {"name": "cm-2"}},
                                ],
                                "image": "nginx:latest",
                                "imagePullPolicy": "Always",
                                "name": "test-app",
                                "volumeMounts": [
                                    {"mountPath": "/etc/config", "name": "data-vol"}
                                ],
                            }
                        ],
                        "imagePullSecrets": [{"name": "regcred"}],
                        "volumes": [
                            {
                                "configMap": {
                                    "items": [{"key": "app.conf", "path": "app.conf"}],
                                    "name": "my-cm",
                                },
                                "name": "data-vol",
                            }
                        ],
                    },
                },
            },
        }

    def test_minimal_manifest_defaults(self, deployment, mock_apps_api):
        deployment.create(image="nginx", command=["/bin/sh"])
        body = mock_apps_api.create_namespaced_deployment.call_args.kwargs["body"]
        assert ApiClient().sanitize_for_serialization(body) == {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "metadata": {
                "labels": {"app": "test-app"},
                "name": "test-app",
                "namespace": "test-ns",
            },
            "spec": {
                "replicas": 1,
                "selector": {"matchLabels": {"app": "test-app"}},
                "template": {
                    "metadata": {"labels": {"app": "test-app"}},
                    "spec": {
                        "containers": [
                            {
                                "command": ["/bin/sh"],
                                "env": [],
                                "envFrom": [],
                                "image": "nginx",
                                "imagePullPolicy": "",
                                "name": "test-app",
                            }
                        ]
                    },
                },
            },
        }

    def test_zero_replicas_empty_secret_and_none_command(
        self, deployment, mock_apps_api
    ):
        deployment.create(
            image="nginx",
            command=None,
            image_pull_secrets="",
            replicas=0,
        )
        wire = ApiClient().sanitize_for_serialization(
            mock_apps_api.create_namespaced_deployment.call_args.kwargs["body"]
        )
        assert wire["spec"]["replicas"] == 0
        pod_spec = wire["spec"]["template"]["spec"]
        assert "imagePullSecrets" not in pod_spec
        assert "command" not in pod_spec["containers"][0]

    def test_env_from_state_is_isolated_per_instance(self, deployment):
        other = make_resource(Deployment, app_name="other-app", namespace="test-ns")
        deployment.add_env_from("shared-cm")
        other.create(image="nginx", command=["/bin/sh"])
        body = other.apps_api.create_namespaced_deployment.call_args.kwargs["body"]
        assert body.spec.template.spec.containers[0].env_from == []

    @pytest.mark.parametrize("missing_param", list(FULL_VOLUME_KWARGS))
    @pytest.mark.parametrize("missing_value", [None, ""])
    def test_volume_omitted_when_any_param_missing_or_empty(
        self, deployment, mock_apps_api, missing_param, missing_value
    ):
        vol_kwargs = dict(FULL_VOLUME_KWARGS)
        vol_kwargs[missing_param] = missing_value
        deployment.create(image="nginx", command=["/bin/sh"], **vol_kwargs)
        body = mock_apps_api.create_namespaced_deployment.call_args.kwargs["body"]
        assert body.spec.template.spec.containers[0].volume_mounts is None
        assert body.spec.template.spec.volumes is None

    def test_body_stays_mutable_for_callers_that_stamp_extra_fields(self, deployment):
        body = deployment.__create_body__(
            image="nginx",
            command=["/bin/sh"],
            image_pull_secrets=None,
            image_pull_policy=None,
            env_vars=None,
        )
        body.spec.template.metadata.annotations = {"rev": "2"}
        body.spec.template.spec.containers[0].resources = V1ResourceRequirements(
            requests={"cpu": "50m"}
        )
        wire = ApiClient().sanitize_for_serialization(body)
        assert wire["spec"]["template"]["metadata"]["annotations"] == {"rev": "2"}
        container = wire["spec"]["template"]["spec"]["containers"][0]
        assert container["resources"] == {"requests": {"cpu": "50m"}}


class TestDeploymentApiCalls:
    @pytest.mark.parametrize(
        ("method_name", "api_method_name", "status"),
        [
            ("create", "create_namespaced_deployment", 409),
            ("update", "replace_namespaced_deployment", 500),
        ],
    )
    def test_write_ops_propagate_api_exception(
        self, deployment, mock_apps_api, method_name, api_method_name, status
    ):
        getattr(mock_apps_api, api_method_name).side_effect = make_api_exception(status)
        with pytest.raises(ApiException) as exc_info:
            getattr(deployment, method_name)(image="nginx", command=["/bin/sh"])
        assert exc_info.value.status == status

    def test_delete_sends_foreground_propagation_and_grace_period(
        self, deployment, mock_apps_api
    ):
        deployment.delete()
        mock_apps_api.delete_namespaced_deployment.assert_called_once()
        call_kwargs = mock_apps_api.delete_namespaced_deployment.call_args.kwargs
        assert call_kwargs["name"] == "test-app"
        assert call_kwargs["namespace"] == "test-ns"
        assert ApiClient().sanitize_for_serialization(call_kwargs["body"]) == {
            "gracePeriodSeconds": 5,
            "propagationPolicy": "Foreground",
        }

    def test_delete_404_is_ignored_and_logged(self, deployment, mock_apps_api, caplog):
        mock_apps_api.delete_namespaced_deployment.side_effect = make_api_exception(404)
        with caplog.at_level(logging.WARNING):
            deployment.delete()
        assert "test-app" in caplog.text
        assert "not found" in caplog.text.lower()

    @pytest.mark.parametrize("status_code", [400, 403, 409, 500, 503])
    def test_delete_non_404_raises(self, deployment, mock_apps_api, status_code):
        mock_apps_api.delete_namespaced_deployment.side_effect = make_api_exception(
            status_code
        )
        with pytest.raises(ApiException) as exc_info:
            deployment.delete()
        assert exc_info.value.status == status_code
