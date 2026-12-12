from unittest.mock import MagicMock

import pytest
from kubernetes.config import ConfigException

from k8s_utils import ConfigMap, Deployment, Ingress, Pod, Service
from k8s_utils.base import BaseConfig


def _patch_base_deps(monkeypatch):
    mocks = {
        "incluster": MagicMock(),
        "kubeconfig": MagicMock(),
        "apps": MagicMock(),
        "core": MagicMock(),
        "networking": MagicMock(),
    }
    monkeypatch.setattr(
        "k8s_utils.base.config.load_incluster_config", mocks["incluster"]
    )
    monkeypatch.setattr("k8s_utils.base.config.load_kube_config", mocks["kubeconfig"])
    monkeypatch.setattr("k8s_utils.base.client.AppsV1Api", mocks["apps"])
    monkeypatch.setattr("k8s_utils.base.client.CoreV1Api", mocks["core"])
    monkeypatch.setattr("k8s_utils.base.client.NetworkingV1Api", mocks["networking"])
    return mocks


def test_incluster_mode_loads_incluster_config_and_wires_clients(monkeypatch):
    mocks = _patch_base_deps(monkeypatch)
    bc = BaseConfig(sa_enabled=True, config_file="/ignored")
    mocks["incluster"].assert_called_once_with()
    mocks["kubeconfig"].assert_not_called()
    assert bc.apps_api is mocks["apps"].return_value
    assert bc.api is mocks["core"].return_value
    assert bc.networking_api is mocks["networking"].return_value


@pytest.mark.parametrize("config_file", [None, "/tmp/kube"])
def test_kubeconfig_mode_loads_kube_config_and_wires_clients(monkeypatch, config_file):
    mocks = _patch_base_deps(monkeypatch)
    bc = BaseConfig(sa_enabled=False, config_file=config_file)
    mocks["kubeconfig"].assert_called_once_with(config_file=config_file)
    mocks["incluster"].assert_not_called()
    assert bc.apps_api is mocks["apps"].return_value
    assert bc.api is mocks["core"].return_value
    assert bc.networking_api is mocks["networking"].return_value


@pytest.mark.parametrize(
    ("sa_enabled", "loader_key"),
    [(True, "incluster"), (False, "kubeconfig")],
)
def test_config_load_error_propagates_without_creating_clients(
    monkeypatch, sa_enabled, loader_key
):
    mocks = _patch_base_deps(monkeypatch)
    mocks[loader_key].side_effect = ConfigException("no config")
    with pytest.raises(ConfigException, match="no config"):
        BaseConfig(sa_enabled=sa_enabled, config_file="/bad/path")
    mocks["apps"].assert_not_called()
    mocks["core"].assert_not_called()
    mocks["networking"].assert_not_called()


@pytest.mark.parametrize(
    ("cls", "args"),
    [
        (ConfigMap, ("cm", "ns")),
        (Deployment, ("app", "ns")),
        (Ingress, ("app", "ns", "example.com")),
        (Pod, ("pod", "ns")),
        (Service, ("svc", "ns")),
    ],
)
def test_all_resources_forward_config_options(monkeypatch, cls, args):
    mocks = _patch_base_deps(monkeypatch)
    cls(*args, sa_enabled=True)
    mocks["incluster"].assert_called_once_with()
    mocks["kubeconfig"].assert_not_called()

    cls(*args, sa_enabled=False, config_file="/tmp/custom-kubeconfig")
    mocks["kubeconfig"].assert_called_once_with(config_file="/tmp/custom-kubeconfig")


@pytest.mark.parametrize("cls", [ConfigMap, Deployment, Pod])
def test_default_namespace_is_default(monkeypatch, cls):
    _patch_base_deps(monkeypatch)
    assert cls("res", sa_enabled=False).namespace == "default"
