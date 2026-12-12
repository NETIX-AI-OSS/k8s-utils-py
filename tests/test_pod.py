import logging
from unittest.mock import MagicMock

import pytest
from kubernetes.client import ApiException

from tests.conftest import make_api_exception


class TestGetPods:
    @pytest.mark.parametrize("items", [[], ["pod-a", "pod-b"]])
    def test_get_pods_returns_items_from_namespace(self, pod, mock_core_api, items):
        mock_core_api.list_namespaced_pod.return_value = MagicMock(items=items)
        assert pod.get_pods() == items
        mock_core_api.list_namespaced_pod.assert_called_once_with(namespace="test-ns")

    @pytest.mark.parametrize("status_code", [404, 500])
    def test_get_pods_returns_none_and_logs_error_on_api_exception(
        self, pod, mock_core_api, caplog, status_code
    ):
        mock_core_api.list_namespaced_pod.side_effect = make_api_exception(status_code)
        with caplog.at_level(logging.ERROR):
            assert pod.get_pods() is None
        assert "test-ns" in caplog.text
        assert "error" in caplog.text.lower()


class TestPodDelete:
    def test_delete_calls_api_with_name_and_namespace(self, pod, mock_core_api):
        pod.delete()
        mock_core_api.delete_namespaced_pod.assert_called_once_with(
            "test-pod", "test-ns"
        )

    def test_delete_404_is_ignored_and_logged(self, pod, mock_core_api, caplog):
        mock_core_api.delete_namespaced_pod.side_effect = make_api_exception(404)
        with caplog.at_level(logging.WARNING):
            pod.delete()
        assert "test-pod" in caplog.text
        assert "not found" in caplog.text.lower()

    @pytest.mark.parametrize("status_code", [400, 403, 500, 503])
    def test_delete_non_404_raises(self, pod, mock_core_api, status_code):
        mock_core_api.delete_namespaced_pod.side_effect = make_api_exception(
            status_code
        )
        with pytest.raises(ApiException) as exc_info:
            pod.delete()
        assert exc_info.value.status == status_code
