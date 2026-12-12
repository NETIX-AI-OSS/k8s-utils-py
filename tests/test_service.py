import logging

import pytest
from kubernetes.client import ApiClient, ApiException

from tests.conftest import make_api_exception


class TestServiceCreate:
    @pytest.mark.parametrize("target_port", [3000, 8080])
    def test_create_sends_v1_manifest_with_port_80_and_target_port(
        self, service, mock_core_api, target_port
    ):
        service.create(port=target_port)
        mock_core_api.create_namespaced_service.assert_called_once()
        call_kwargs = mock_core_api.create_namespaced_service.call_args.kwargs
        assert call_kwargs["namespace"] == "test-ns"
        assert ApiClient().sanitize_for_serialization(call_kwargs["body"]) == {
            "apiVersion": "v1",
            "kind": "Service",
            "metadata": {"name": "test-svc", "namespace": "test-ns"},
            "spec": {
                "ports": [{"port": 80, "protocol": "TCP", "targetPort": target_port}],
                "selector": {"app": "test-svc"},
            },
        }

    def test_create_propagates_api_exception(self, service, mock_core_api):
        mock_core_api.create_namespaced_service.side_effect = make_api_exception(409)
        with pytest.raises(ApiException) as exc_info:
            service.create(port=8080)
        assert exc_info.value.status == 409


class TestServiceDelete:
    def test_delete_calls_api_with_name_and_namespace(self, service, mock_core_api):
        service.delete()
        mock_core_api.delete_namespaced_service.assert_called_once_with(
            name="test-svc", namespace="test-ns"
        )

    def test_delete_404_is_ignored_and_logged(self, service, mock_core_api, caplog):
        mock_core_api.delete_namespaced_service.side_effect = make_api_exception(404)
        with caplog.at_level(logging.WARNING):
            service.delete()
        assert "test-svc" in caplog.text
        assert "not found" in caplog.text.lower()

    @pytest.mark.parametrize("status_code", [400, 403, 500, 503])
    def test_delete_non_404_raises(self, service, mock_core_api, status_code):
        mock_core_api.delete_namespaced_service.side_effect = make_api_exception(
            status_code
        )
        with pytest.raises(ApiException) as exc_info:
            service.delete()
        assert exc_info.value.status == status_code
