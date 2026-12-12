from unittest.mock import MagicMock, patch

import pytest
from kubernetes.client import ApiException

from k8s_utils import ConfigMap, Deployment, Ingress, Pod, Service


def make_resource(
    cls,
    *args,
    apps_api=None,
    core_api=None,
    networking_api=None,
    **kwargs,
):
    with (
        patch("k8s_utils.base.config.load_kube_config"),
        patch("k8s_utils.base.client.AppsV1Api", return_value=apps_api or MagicMock()),
        patch("k8s_utils.base.client.CoreV1Api", return_value=core_api or MagicMock()),
        patch(
            "k8s_utils.base.client.NetworkingV1Api",
            return_value=networking_api or MagicMock(),
        ),
    ):
        return cls(*args, sa_enabled=False, **kwargs)


@pytest.fixture
def mock_apps_api():
    return MagicMock()


@pytest.fixture
def mock_core_api():
    return MagicMock()


@pytest.fixture
def mock_networking_api():
    return MagicMock()


@pytest.fixture
def deployment(mock_apps_api, mock_core_api, mock_networking_api):
    return make_resource(
        Deployment,
        app_name="test-app",
        namespace="test-ns",
        apps_api=mock_apps_api,
        core_api=mock_core_api,
        networking_api=mock_networking_api,
    )


@pytest.fixture
def service(mock_core_api):
    return make_resource(
        Service, app_name="test-svc", namespace="test-ns", core_api=mock_core_api
    )


@pytest.fixture
def ingress(mock_networking_api):
    return make_resource(
        Ingress,
        app_name="test-app",
        namespace="test-ns",
        domain_name="example.com",
        networking_api=mock_networking_api,
    )


@pytest.fixture
def configmap(mock_core_api):
    return make_resource(
        ConfigMap, name="test-cm", namespace="test-ns", core_api=mock_core_api
    )


@pytest.fixture
def pod(mock_core_api):
    return make_resource(
        Pod, name="test-pod", namespace="test-ns", core_api=mock_core_api
    )


def make_api_exception(status: int) -> ApiException:
    exc = ApiException(status=status)
    exc.status = status
    return exc
