import os

import kubernetes
import pytest

import k8s_utils


def test_public_package_exports():
    expected = ["ConfigMap", "Deployment", "Ingress", "Pod", "Service"]
    assert k8s_utils.__all__ == expected
    for symbol in expected:
        assert getattr(k8s_utils, symbol).__name__ == symbol
    assert k8s_utils.__version__ == "1.3.0"


def test_installed_kubernetes_matches_ci_matrix():
    expected_major = os.environ.get("K8S_CLIENT_MAJOR")
    if not expected_major:
        pytest.skip("K8S_CLIENT_MAJOR is only set by the CI matrix")
    assert kubernetes.__version__.split(".")[0] == expected_major
