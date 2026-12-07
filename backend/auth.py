"""Compatibility shim: authentication lives in app.core.security."""
from app.core.security import (  # noqa: F401
    ALGORITHM,
    create_access_token,
    get_current_user,
    get_password_hash,
    oauth2_scheme,
    require_admin,
    verify_password,
)
