import logging

import pytest
from kubernetes.client import ApiException

from tests.conftest import make_api_exception


@pytest.mark.parametrize(
    ("method_name", "api_method_name", "success_message"),
    [
        (
            "create",
            "create_namespaced_config_map",
            "Created configmap test-cm in namespace test-ns.",
        ),
        (
            "update",
            "patch_namespaced_config_map",
            "Updated configmap test-cm in namespace test-ns.",
        ),
    ],
)
class TestConfigMapWriteLogging:
    def test_rejected_call_logs_no_success(
        self,
        configmap,
        mock_core_api,
        caplog,
        method_name,
        api_method_name,
        success_message,
    ):
        getattr(mock_core_api, api_method_name).side_effect = make_api_exception(403)

        with caplog.at_level(logging.INFO), pytest.raises(ApiException):
            getattr(configmap, method_name)(filename="app.conf", content="data=1")

        assert caplog.messages == []

    def test_successful_call_logs_one_line_without_content(
        self,
        configmap,
        mock_core_api,
        caplog,
        method_name,
        api_method_name,
        success_message,
    ):
        with caplog.at_level(logging.INFO):
            getattr(configmap, method_name)(filename="app.conf", content="data=1")

        getattr(mock_core_api, api_method_name).assert_called_once()
        assert caplog.messages == [success_message]
