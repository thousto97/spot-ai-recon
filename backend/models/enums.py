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
    ESCALATED_BY_HUMAN = "ESCALATED_BY_HUMAN"
    # Workflow Completion: accountant resolves without requiring AI investigation
    RESOLVED_MANUALLY = "RESOLVED_MANUALLY"


class AuditEventType(str, Enum):
    # System events
    RUN_COMPLETED = "RUN_COMPLETED"
    EXCEPTION_CREATED = "EXCEPTION_CREATED"
    # AI events
    INVESTIGATION_COMPLETED = "INVESTIGATION_COMPLETED"
    INVESTIGATION_REFRESHED = "INVESTIGATION_REFRESHED"
    # Status transitions
    STATUS_CHANGED = "STATUS_CHANGED"
    # Human decisions
    RESOLUTION_APPROVED = "RESOLUTION_APPROVED"
    RESOLUTION_MODIFIED = "RESOLUTION_MODIFIED"
    FINDING_REJECTED = "FINDING_REJECTED"
    HUMAN_ESCALATED = "HUMAN_ESCALATED"
    # Workflow Completion: manual resolution without AI
    MANUAL_RESOLUTION = "MANUAL_RESOLUTION"
    # Final
    EXCEPTION_RESOLVED = "EXCEPTION_RESOLVED"


class ResolutionType(str, Enum):
    """
    Structured resolution type — what kind of accounting action is intended.
    Determines which additional fields are required/shown in the resolution form.
    """
    NO_ADJUSTMENT_REQUIRED = "NO_ADJUSTMENT_REQUIRED"
    RECLASSIFICATION = "RECLASSIFICATION"
    TIMING_ITEM = "TIMING_ITEM"
    DUPLICATE_CORRECTION = "DUPLICATE_CORRECTION"
    MISSING_ENTRY = "MISSING_ENTRY"
    OTHER = "OTHER"


class RootCause(str, Enum):
    DUPLICATE = "DUPLICATE"
    MISSING_GL = "MISSING_GL"
    TIMING_DIFFERENCE = "TIMING_DIFFERENCE"
    PROCESSOR_FEE = "PROCESSOR_FEE"
    ACCOUNT_MISCODING = "ACCOUNT_MISCODING"
    OTHER = "OTHER"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
