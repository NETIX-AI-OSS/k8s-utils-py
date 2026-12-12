import logging

import pytest
from kubernetes.client import ApiException

from k8s_utils import ConfigMap
from tests.conftest import make_api_exception, make_resource


class TestConfigMapLocalState:
    def test_upsert_overwrite_delete_and_instance_isolation(self, configmap):
        other = make_resource(ConfigMap, name="other-cm", namespace="test-ns")
        assert configmap.data == {}

        configmap.upsert_key("key1", "old")
        configmap.upsert_key("key1", "new")
        assert configmap.data == {"key1": "new"}
        assert other.data == {}

        configmap.delete_key("key1")
        assert configmap.data == {}

        with pytest.raises(KeyError):
            configmap.delete_key("key1")

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (b"hello world", "aGVsbG8gd29ybGQ="),
            (b"\x00\x01\x02", "AAEC"),
            (b"", ""),
        ],
    )
    def test_upsert_key_binary_encodes_to_base64_str(self, configmap, raw, expected):
        configmap.upsert_key_binary("binkey", raw)
        assert type(configmap.data["binkey"]) is str
        assert configmap.data["binkey"] == expected


@pytest.mark.parametrize(
    ("method_name", "api_method_name", "passes_name"),
    [
        ("create", "create_namespaced_config_map", False),
        ("update", "patch_namespaced_config_map", True),
    ],
)
class TestConfigMapWriteOps:
    def test_inline_args_build_body_return_response_and_preserve_local_data(
        self, configmap, mock_core_api, method_name, api_method_name, passes_name
    ):
        api_fn = getattr(mock_core_api, api_method_name)
        configmap.upsert_key("local-key", "local-val")

        result = getattr(configmap, method_name)(filename="app.conf", content="data=1")

        assert result is api_fn.return_value
        expected_kwargs = {
            "namespace": "test-ns",
            "body": {
                "apiVersion": "v1",
                "kind": "ConfigMap",
                "metadata": {"name": "test-cm", "namespace": "test-ns"},
                "data": {"app.conf": "data=1"},
            },
        }
        if passes_name:
            expected_kwargs["name"] = "test-cm"
        api_fn.assert_called_once_with(**expected_kwargs)
        assert configmap.data == {"local-key": "local-val"}

    def test_inline_allows_empty_string_content(
        self, configmap, mock_core_api, method_name, api_method_name, passes_name
    ):
        api_fn = getattr(mock_core_api, api_method_name)
        getattr(configmap, method_name)(filename="empty.conf", content="")
        body = api_fn.call_args.kwargs["body"]
        assert body["data"] == {"empty.conf": ""}

    def test_without_inline_args_uses_copy_of_accumulated_data(
        self, configmap, mock_core_api, method_name, api_method_name, passes_name
    ):
        api_fn = getattr(mock_core_api, api_method_name)
        configmap.upsert_key("app.conf", "data=1")
        configmap.upsert_key_binary("blob", b"\x00\x01")

        getattr(configmap, method_name)()
        configmap.upsert_key("later", "mutated")

        body = api_fn.call_args.kwargs["body"]
        assert body["data"] == {"app.conf": "data=1", "blob": "AAE="}

    @pytest.mark.parametrize(
        "kwargs",
        [{"filename": "app.conf"}, {"content": "data=1"}],
    )
    def test_rejects_partial_inline_args_without_calling_api(
        self,
        configmap,
        mock_core_api,
        method_name,
        api_method_name,
        passes_name,
        kwargs,
    ):
        api_fn = getattr(mock_core_api, api_method_name)
        with pytest.raises(ValueError, match="filename and content"):
            getattr(configmap, method_name)(**kwargs)
        api_fn.assert_not_called()

    def test_propagates_api_exception(
        self, configmap, mock_core_api, method_name, api_method_name, passes_name
    ):
        api_fn = getattr(mock_core_api, api_method_name)
        api_fn.side_effect = make_api_exception(409)
        with pytest.raises(ApiException) as exc_info:
            getattr(configmap, method_name)(filename="app.conf", content="data=1")
        assert exc_info.value.status == 409


class TestConfigMapDelete:
    def test_delete_calls_api_with_name_and_namespace(self, configmap, mock_core_api):
        configmap.delete()
        mock_core_api.delete_namespaced_config_map.assert_called_once_with(
            name="test-cm", namespace="test-ns"
        )

    def test_delete_404_is_ignored_and_logged(self, configmap, mock_core_api, caplog):
        mock_core_api.delete_namespaced_config_map.side_effect = make_api_exception(404)
        with caplog.at_level(logging.WARNING):
            configmap.delete()
        assert "test-cm" in caplog.text
        assert "not found" in caplog.text.lower()

    @pytest.mark.parametrize("status_code", [400, 403, 500, 503])
    def test_delete_non_404_raises(self, configmap, mock_core_api, status_code):
        mock_core_api.delete_namespaced_config_map.side_effect = make_api_exception(
            status_code
        )
        with pytest.raises(ApiException) as exc_info:
            configmap.delete()
        assert exc_info.value.status == status_code
