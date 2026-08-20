"""Admin action audit logging."""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models.admin_audit_log import AdminAuditLog

logger = logging.getLogger(__name__)


class AdminAuditService:
    def log_action(
        self,
        db: Session,
        *,
        admin_user_id: str,
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        details: Optional[dict[str, Any] | str] = None,
        ip_address: Optional[str] = None,
    ) -> AdminAuditLog:
        details_text: Optional[str] = None
        if isinstance(details, dict):
            details_text = json.dumps(details, default=str)
        elif details:
            details_text = str(details)

        entry = AdminAuditLog(
            admin_user_id=admin_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details_text,
            ip_address=ip_address,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        logger.info(
            "audit action=%s resource=%s/%s admin=%s",
            action,
            resource_type,
            resource_id,
            admin_user_id,
        )
        return entry
