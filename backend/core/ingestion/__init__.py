"""
Ingestion package — exports all adapters for convenience.
"""
from backend.core.ingestion.ap import APIngester
from backend.core.ingestion.bank import BankIngester
from backend.core.ingestion.base import IngestionResult, SourceIngester
from backend.core.ingestion.gl import GLIngester
from backend.core.ingestion.processor import ProcessorIngester

__all__ = [
    "SourceIngester",
    "IngestionResult",
    "GLIngester",
    "BankIngester",
    "APIngester",
    "ProcessorIngester",
]
