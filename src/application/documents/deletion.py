"""Delete one document from the store: database first, then the files (D-030)."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.domain.ports import IngestWriter, SourceFiles


@dataclass
class DeleteResult:
    source: str
    files: list[str] = field(default_factory=list)


def delete_document(source: str, writer: IngestWriter, files: SourceFiles | None) -> DeleteResult:
    """Database first, so nothing can be searched or cited even if the file step fails;
    calling it again finishes a deletion that stopped halfway."""
    writer.delete_document(source)
    removed = files.delete(source) if files is not None else []
    return DeleteResult(source, removed)
