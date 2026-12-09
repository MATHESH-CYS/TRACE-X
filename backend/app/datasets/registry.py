from fastapi import status

from app.core.exceptions import AppError
from app.datasets.base import BaseDatasetProcessor
from app.datasets.processors import (
    CertInsiderProcessor,
    CicIds2017Processor,
    EnronEmailProcessor,
    OpenSSHProcessor,
    PaySimProcessor,
    PhishingEmailProcessor,
)


class DatasetProcessorRegistry:
    """Registry dispatching research datasets to independent format processors."""

    def __init__(self, processors: list[BaseDatasetProcessor]) -> None:
        self._processors = {p.dataset_id: p for p in processors}

    def get(self, dataset_id: str) -> BaseDatasetProcessor:
        processor = self._processors.get(dataset_id)
        if processor is None:
            raise AppError(
                f"No dataset processor registered for '{dataset_id}'.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="VALIDATION_ERROR",
                details={"supported_datasets": sorted(self._processors.keys())},
            )
        return processor

    def supported_datasets(self) -> list[str]:
        return sorted(self._processors.keys())


def get_dataset_processor_registry() -> DatasetProcessorRegistry:
    """Return registry wired with all Milestone 8.1 research dataset processors."""
    return DatasetProcessorRegistry(
        [
            OpenSSHProcessor(),
            EnronEmailProcessor(),
            CertInsiderProcessor(),
            PaySimProcessor(),
            CicIds2017Processor(),
            PhishingEmailProcessor(),
        ]
    )
