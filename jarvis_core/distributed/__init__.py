"""jarvis_core/distributed — Master-Satellite Node Protocol (Phase F)."""

from jarvis_core.distributed.node_protocol import (
    CONFIRMATION_REQUIRED_ACTIONS,
    DEFAULT_ALLOWED_REMOTE_ACTIONS,
    FORBIDDEN_REMOTE_ACTIONS,
    DistributedNodeRegistry,
    SatelliteDeviceRecord,
)

__all__ = [
    "CONFIRMATION_REQUIRED_ACTIONS",
    "DEFAULT_ALLOWED_REMOTE_ACTIONS",
    "FORBIDDEN_REMOTE_ACTIONS",
    "DistributedNodeRegistry",
    "SatelliteDeviceRecord",
]
