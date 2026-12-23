from typing import Any, Optional


def _require_database_access(
    connector_manager: Any, database_name: str, owner_id: Optional[str]
) -> Any:
    """Authorize a datasource before its cached connector can be retrieved."""

    database_record = connector_manager.storage.get_by_names(database_name)
    if database_record is None:
        raise ValueError("Selected database does not exist")
    # Match the upstream data-source listing: an empty user_id is shared.
    # A display name is not a stable ownership identifier.
    database_owner = getattr(database_record, "user_id", None)
    if database_owner and database_owner != owner_id:
        raise PermissionError("Selected database is not available")
    return database_record
