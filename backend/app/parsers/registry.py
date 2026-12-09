from typing import Optional

from app.parsers.base import BaseEvidenceParser
from app.parsers.csv_parser import CsvEvidenceParser
from app.parsers.json_parser import JsonEvidenceParser
from app.parsers.log_parser import LogEvidenceParser
from app.parsers.txt_parser import TxtEvidenceParser


class ParserRegistry:
    """Maps normalized file extensions to concrete parser implementations."""

    def __init__(self) -> None:
        self._parsers: dict[str, BaseEvidenceParser] = {}

    def register(self, parser: BaseEvidenceParser) -> None:
        for ext in parser.supported_extensions:
            self._parsers[ext.lower().lstrip(".")] = parser

    def get_parser(self, file_type: str) -> Optional[BaseEvidenceParser]:
        if not file_type:
            return None
        return self._parsers.get(file_type.lower().lstrip("."))

    def supports(self, file_type: str) -> bool:
        return self.get_parser(file_type) is not None

    def supported_types(self) -> list[str]:
        return sorted(self._parsers.keys())


def get_default_parser_registry() -> ParserRegistry:
    """Build the default Milestone 3 parser registry (TXT, LOG, CSV, JSON)."""
    registry = ParserRegistry()
    registry.register(TxtEvidenceParser())
    registry.register(LogEvidenceParser())
    registry.register(CsvEvidenceParser())
    registry.register(JsonEvidenceParser())
    return registry
