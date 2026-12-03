"""
Shared enumerations used across Spot models.
"""
from __future__ import annotations

from enum import Enum


class SourceSystem(str, Enum):
    GL = "GL"
    BANK = "BANK"
    AP = "AP"
    PROCESSOR = "PROCESSOR"


class RunStatus(str, Enum):
    RUNNING = "RUNNING"
    COMPLETE = "COMPLETE"
    FAILED = "FAILED"


class MatchType(str, Enum):
    EXACT = "EXACT"
    DATE_TOLERANCE = "DATE_TOLERANCE"
    AMOUNT_TOLERANCE = "AMOUNT_TOLERANCE"
    PROCESSOR_FEE = "PROCESSOR_FEE"
    ONE_TO_MANY = "ONE_TO_MANY"
    # Legacy alias kept for backward compatibility
    TOLERANCE = "TOLERANCE"


class ExceptionType(str, Enum):
    PROCESSOR_FEE = "PROCESSOR_FEE"
    DUPLICATE = "DUPLICATE"
    MISSING_GL = "MISSING_GL"
    TIMING_DIFFERENCE = "TIMING_DIFFERENCE"
    AMBIGUOUS = "AMBIGUOUS"
    UNCLASSIFIED = "UNCLASSIFIED"


class Materiality(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ExceptionStatus(str, Enum):
    NEW = "NEW"
    INVESTIGATED = "INVESTIGATED"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    REQUIRES_REVIEW = "REQUIRES_REVIEW"
    ESCALATED = "ESCALATED"
    RESOLVED = "RESOLVED"


class ResolutionAction(str, Enum):
    APPROVED = "APPROVED"
    MODIFIED = "MODIFIED"
    REJECTED = "REJECTED"
    ESCALATED = "ESCALATED"


class RootCause(str, Enum):
    DUPLICATE = "DUPLICATE"
    MISSING_GL = "MISSING_GL"
    TIMING_DIFFERENCE = "TIMING_DIFFERENCE"
    PROCESSOR_FEE = "PROCESSOR_FEE"
    ACCOUNT_MISCODING = "ACCOUNT_MISCODING"
    OTHER = "OTHER"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
