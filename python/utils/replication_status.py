from enum import Enum


# class syntax
class ExecutionStatus(Enum):
    PENDING = 'PENDING'
    IN_PROGRESS = 'IN PROGRESS'
    OK = 'OK'
    CANCELLED = 'CANCELLED'
    FAILED = 'FAILED'
