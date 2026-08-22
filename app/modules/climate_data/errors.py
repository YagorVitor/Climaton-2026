"""Failures specific to deterministic climate-data ingestion."""


class ClimateDataImportError(Exception):
    """Base error for an import that cannot be safely processed."""


class CsvSchemaError(ClimateDataImportError):
    """The CSV header does not match the approved source schema."""


class CsvParsingError(ClimateDataImportError):
    """The CSV stream is malformed and cannot be read safely."""


class ImportInProgressError(ClimateDataImportError):
    """An import with the same checksum is already being persisted."""
