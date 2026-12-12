import logging
from unittest.mock import MagicMock

import pytest
from kubernetes.client import ApiClient, ApiException

from k8s_utils import Ingress
from tests.conftest import make_api_exception, make_resource

EXPECTED_DEFAULT_ANNOTATIONS = {
    "kubernetes.io/ingress.class": "nginx",
    "nginx.ingress.kubernetes.io/add-headers": "X-Frame-Options: SAMEORIGIN",
    "nginx.ingress.kubernetes.io/use-gzip": "true",
    "nginx.ingress.kubernetes.io/enable-brotli": "true",
    "nginx.ingress.kubernetes.io/enable-modsecurity": "true",
    "nginx.ingress.kubernetes.io/enable-owasp-modsecurity-crs": "true",
    "nginx.ingress.kubernetes.io/modsecurity-transaction-id": "$request_id",
    "nginx.ingress.kubernetes.io/limit-connection": "60",
    "nginx.ingress.kubernetes.io/limit-rpm": "600",
    "nginx.ingress.kubernetes.io/ssl-redirect": "true",
    "cert-manager.io/cluster-issuer": "letsencrypt-prod",
    "nginx.ingress.kubernetes.io/proxy-body-size": "0",
    "nginx.ingress.kubernetes.io/proxy-read-timeout": "600",
    "nginx.ingress.kubernetes.io/proxy-send-timeout": "600",
    "kubernetes.io/tls-acme": "true",
}


class TestIngressCreate:
    def test_create_manifest_wire_format_and_namespace(
        self, ingress, mock_networking_api
    ):
        ingress.create(port=8080, service_name="my-svc", username="alice")

        mock_networking_api.create_namespaced_ingress.assert_called_once()
        call_kwargs = mock_networking_api.create_namespaced_ingress.call_args.kwargs
        assert call_kwargs["namespace"] == "test-ns"
        assert ApiClient().sanitize_for_serialization(call_kwargs["body"]) == {
            "apiVersion": "networking.k8s.io/v1",
            "kind": "Ingress",
            "metadata": {
                "name": "test-app-ingress",
                "annotations": EXPECTED_DEFAULT_ANNOTATIONS,
            },
            "spec": {
                "tls": [
                    {
                        "hosts": ["alice.cdr.example.com"],
                        "secretName": "alice-code-tls",
                    }
                ],
                "rules": [
                    {
                        "host": "alice.cdr.example.com",
                        "http": {
                            "paths": [
                                {
                                    "path": "/",
                                    "pathType": "Prefix",
                                    "backend": {
                                        "service": {
                                            "name": "my-svc",
                                            "port": {"number": 8080},
                                        }
                                    },
                                }
                            ]
                        },
                    }
                ],
            },
        }

    @pytest.mark.parametrize(
        ("username", "domain", "expected_host", "expected_secret"),
        [
            ("alice", "example.com", "alice.cdr.example.com", "alice-code-tls"),
            ("bob", "mysite.io", "bob.cdr.mysite.io", "bob-code-tls"),
            ("charlie", "dev.internal", "charlie.cdr.dev.internal", "charlie-code-tls"),
        ],
    )
    def test_host_and_tls_formula(
        self, username, domain, expected_host, expected_secret
    ):
        mock_net = MagicMock()
        ing = make_resource(Ingress, "app", "ns", domain, networking_api=mock_net)
        ing.create(port=80, service_name="svc", username=username)
        body = mock_net.create_namespaced_ingress.call_args.kwargs["body"]
        assert body.spec.rules[0].host == expected_host
        assert body.spec.tls[0].hosts == [expected_host]
        assert body.spec.tls[0].secret_name == expected_secret

    def test_custom_annotations_do_not_leak_between_instances(self, ingress):
        other = make_resource(Ingress, "other-app", "test-ns", "example.com")
        ingress.annotations["custom/key"] = "v1"
        assert "custom/key" not in other.annotations

    def test_create_propagates_api_exception(self, ingress, mock_networking_api):
        mock_networking_api.create_namespaced_ingress.side_effect = make_api_exception(
            409
        )
        with pytest.raises(ApiException) as exc_info:
            ingress.create(port=80, service_name="test-svc", username="alice")
        assert exc_info.value.status == 409


class TestIngressDelete:
    def test_delete_uses_ingress_name_suffix_and_namespace(
        self, ingress, mock_networking_api
    ):
        ingress.delete()
        mock_networking_api.delete_namespaced_ingress.assert_called_once_with(
            name="test-app-ingress", namespace="test-ns"
        )

    def test_delete_404_is_ignored_and_logged(
        self, ingress, mock_networking_api, caplog
    ):
        mock_networking_api.delete_namespaced_ingress.side_effect = make_api_exception(
            404
        )
        with caplog.at_level(logging.WARNING):
            ingress.delete()
        assert "test-app" in caplog.text
        assert "not found" in caplog.text.lower()

    @pytest.mark.parametrize("status_code", [400, 403, 500, 503])
    def test_delete_non_404_raises(self, ingress, mock_networking_api, status_code):
        mock_networking_api.delete_namespaced_ingress.side_effect = make_api_exception(
            status_code
        )
        with pytest.raises(ApiException) as exc_info:
            ingress.delete()
        assert exc_info.value.status == status_code
