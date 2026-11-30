from enum import Enum


class DataClassification(str, Enum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


CLASSIFICATION_RANK: dict[DataClassification, int] = {
    DataClassification.PUBLIC: 0,
    DataClassification.INTERNAL: 1,
    DataClassification.CONFIDENTIAL: 2,
    DataClassification.RESTRICTED: 3,
}


def max_classification(labels: list[DataClassification]) -> DataClassification:
    """Return the highest security classification in a conservative IFC lattice."""
    if not labels:
        return DataClassification.PUBLIC
    return max(labels, key=lambda c: CLASSIFICATION_RANK[c])


class ActionStatus(str, Enum):
    PROPOSED = "PROPOSED"
    VALIDATED = "VALIDATED"
    EVALUATED = "EVALUATED"
    ALLOWED = "ALLOWED"
    DENIED = "DENIED"
    EXECUTED = "EXECUTED"
    FAILED = "FAILED"
    ESCALATED = "ESCALATED"
    QUARANTINED = "QUARANTINED"
    RECOVERY_PROPOSED = "RECOVERY_PROPOSED"
    RECOVERED = "RECOVERED"


class ProtectionMode(str, Enum):
    UNPROTECTED = "unprotected"
    BLANKET_BLOCK = "blanket_block"
    STRATAFENCE = "stratafence"


class AIMode(str, Enum):
    OFFLINE = "offline"
    LIVE = "live"


class PolicyVerdict(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    ESCALATE = "ESCALATE"


class PolicySeverity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"


class AgentRole(str, Enum):
    WORKER = "worker"
    GUARDIAN = "guardian"


class RunStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
