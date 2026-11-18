# Backward compatibility: re-export unified security utilities
from app.core.security import (
    ROLE_PERMISSIONS,
    require_auth,
    require_permission,
    require_platform_admin,
)

__all__ = [
    "ROLE_PERMISSIONS",
    "require_auth",
    "require_permission",
    "require_platform_admin",
]
