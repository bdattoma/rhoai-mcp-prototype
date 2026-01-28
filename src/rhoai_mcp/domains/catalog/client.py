"""Client for Model Catalog operations."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import yaml
from kubernetes import stream
from kubernetes.client import ApiException

from rhoai_mcp.domains.catalog.models import CatalogModel
from rhoai_mcp.utils.errors import NotFoundError, RHOAIError

if TYPE_CHECKING:
    from rhoai_mcp.clients.base import K8sClient

logger = logging.getLogger(__name__)

# Default namespace where model catalog is deployed
MODEL_CATALOG_NAMESPACE = "rhoai-model-registries"
MODEL_CATALOG_POD_LABEL = "app=model-catalog"
MODEL_CATALOG_SOURCE_FILES = {
    "Red Hat AI Models": "shared-data/models-catalog.yaml",
    "Red Hat AI Validated Models": "shared-data/validated-models-catalog.yaml",
}


class ModelCatalogClient:
    """Client for interacting with the RHOAI Model Catalog."""

    def __init__(
        self,
        k8s: "K8sClient",
        namespace: str = MODEL_CATALOG_NAMESPACE,
    ) -> None:
        self._k8s = k8s
        self._namespace = namespace

    def _find_catalog_pod(self) -> str:
        """Find the model-catalog pod name."""
        try:
            pods = self._k8s.core_v1.list_namespaced_pod(
                namespace=self._namespace,
                label_selector=MODEL_CATALOG_POD_LABEL,
            )
            if not pods.items:
                raise NotFoundError(
                    "Pod",
                    f"with label {MODEL_CATALOG_POD_LABEL}",
                    self._namespace,
                )
            # Return the first running pod
            for pod in pods.items:
                if pod.status.phase == "Running":
                    return pod.metadata.name
            # If no running pod, return the first one
            return pods.items[0].metadata.name
        except ApiException as e:
            if e.status == 404:
                raise NotFoundError("Namespace", self._namespace)
            raise RHOAIError(f"Failed to find model-catalog pod: {e.reason}")

    def _read_catalog_file(self, pod_name: str, file_path: str) -> str:
        """Read a catalog file from the pod.

        Args:
            pod_name: The name of the model-catalog pod.
            file_path: The path to the catalog file inside the pod.

        Returns:
            The contents of the catalog file.
        """
        try:
            exec_command = ["cat", file_path]
            response = stream.stream(
                self._k8s.core_v1.connect_get_namespaced_pod_exec,
                pod_name,
                self._namespace,
                command=exec_command,
                container="catalog",
                stderr=True,
                stdin=False,
                stdout=True,
                tty=False,
            )
            return response
        except ApiException as e:
            raise RHOAIError(f"Failed to read catalog file from pod: {e.reason}")

    def _parse_catalog_yaml(self, yaml_content: str) -> list[dict[str, Any]]:
        """Parse the catalog YAML content."""
        try:
            data = yaml.safe_load(yaml_content)
            if not data:
                return []
            # Handle different possible structures
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                # Try common keys
                for key in ["models", "items", "catalog"]:
                    if key in data and isinstance(data[key], list):
                        return data[key]
                # If it's a dict of models
                return [{"name": k, **v} for k, v in data.items() if isinstance(v, dict)]
            return []
        except yaml.YAMLError as e:
            logger.error(f"Failed to parse catalog YAML: {e}")
            raise RHOAIError(f"Failed to parse model catalog: {e}")

    def list_models(self) -> list[CatalogModel]:
        """List all models from the model catalog.

        Reads models from all configured catalog files and combines the results.
        Duplicate models (by name) are deduplicated, with later catalogs taking precedence.

        Returns:
            List of CatalogModel objects with model information.
        """
        pod_name = self._find_catalog_pod()
        logger.info(f"Reading model catalog from pod {pod_name}")

        # Collect all models from all catalog files, tracking which catalog they came from
        # Use a tuple of (model_data, catalog_name)
        all_models_data: list[tuple[dict[str, Any], str]] = []
        for catalog_name, catalog_file in MODEL_CATALOG_SOURCE_FILES.items():
            try:
                logger.info(f"Reading catalog '{catalog_name}' from: {catalog_file}")
                yaml_content = self._read_catalog_file(pod_name, catalog_file)
                models_data = self._parse_catalog_yaml(yaml_content)
                for model_data in models_data:
                    all_models_data.append((model_data, catalog_name))
            except RHOAIError as e:
                logger.warning(f"Failed to read catalog '{catalog_name}': {e}")
                # Continue with other files even if one fails

        # Deduplicate by model name, later entries take precedence
        seen_names: dict[str, tuple[dict[str, Any], str]] = {}
        for model_data, catalog_name in all_models_data:
            name = model_data.get("name", model_data.get("id", "unknown"))
            seen_names[name] = (model_data, catalog_name)

        models = []
        for model_data, catalog_name in seen_names.values():
            model = CatalogModel(
                name=model_data.get("name", model_data.get("id", "unknown")),
                catalog=catalog_name,
                display_name=model_data.get("displayName", model_data.get("display_name")),
                description=model_data.get("description"),
                provider=model_data.get("provider", model_data.get("vendor")),
                tags=model_data.get("tags", model_data.get("labels", [])),
                license=model_data.get("license"),
                task=model_data.get("task", model_data.get("taskType")),
                size=model_data.get("size", model_data.get("modelSize")),
                raw_data=model_data,
            )
            models.append(model)

        return models

    def get_model_names(self) -> list[str]:
        """Get just the names of all models in the catalog.

        Returns:
            List of model names.
        """
        models = self.list_models()
        return [m.name for m in models]

    def get_model(self, name: str) -> CatalogModel | None:
        """Get a specific model by name.

        Args:
            name: The model name to search for.

        Returns:
            CatalogModel if found, None otherwise.
        """
        models = self.list_models()
        for model in models:
            if model.name == name or model.display_name == name:
                return model
        return None

    def search_models(
        self,
        query: str | None = None,
        provider: str | None = None,
        task: str | None = None,
        tags: list[str] | None = None,
    ) -> list[CatalogModel]:
        """Search models by various criteria.

        Args:
            query: Search in name, display_name, and description.
            provider: Filter by provider/vendor.
            task: Filter by task type.
            tags: Filter by tags (any match).

        Returns:
            List of matching CatalogModel objects.
        """
        models = self.list_models()
        results = []

        for model in models:
            # Query search
            if query:
                query_lower = query.lower()
                match = False
                if model.name and query_lower in model.name.lower():
                    match = True
                elif model.display_name and query_lower in model.display_name.lower():
                    match = True
                elif model.description and query_lower in model.description.lower():
                    match = True
                if not match:
                    continue

            # Provider filter
            if provider and model.provider:
                if provider.lower() not in model.provider.lower():
                    continue

            # Task filter
            if task and model.task:
                if task.lower() not in model.task.lower():
                    continue

            # Tags filter
            if tags and model.tags:
                model_tags_lower = [t.lower() for t in model.tags]
                if not any(t.lower() in model_tags_lower for t in tags):
                    continue

            results.append(model)

        return results
