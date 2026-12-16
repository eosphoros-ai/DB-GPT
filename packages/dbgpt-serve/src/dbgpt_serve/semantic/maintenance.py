"""Space-scoped human maintenance of authoritative semantic assets."""

from typing import Any, Dict

from sqlalchemy.exc import IntegrityError

from dbgpt_serve.semantic.models import (
    SemColumnEntity,
    SemEntryEntity,
    SemExampleEntity,
    SemMetricEntity,
    SemRelationEntity,
    SemRuleEntity,
    SemTableEntity,
    dump_json,
    filters_to_dict,
)

ASSETS = {
    "entries": (
        SemEntryEntity,
        {
            "entry_type",
            "target_id",
            "entry_name",
            "entry_comment",
            "synonyms",
            "entry_definition",
        },
    ),
    "metrics": (
        SemMetricEntity,
        {
            "metric_name",
            "metric_comment",
            "metric_type",
            "metric_definition",
            "formula",
            "base_metrics",
            "dimensions",
        },
    ),
    "examples": (
        SemExampleEntity,
        {
            "example_name",
            "question",
            "sql_text",
            "explanation",
            "linked_metrics",
            "linked_tables",
            "status",
        },
    ),
    "relations": (
        SemRelationEntity,
        {
            "left_table_id",
            "left_column_id",
            "right_table_id",
            "right_column_id",
            "join_condition",
            "status",
        },
    ),
    "rules": (
        SemRuleEntity,
        {
            "rule_name",
            "rule_type",
            "rule_definition",
            "rule_condition",
            "rule_action",
            "priority",
            "status",
        },
    ),
}
JSON_FIELDS = {
    "synonyms",
    "base_metrics",
    "dimensions",
    "linked_metrics",
    "linked_tables",
}


class SemanticMaintenance:
    """Edits metadata only; never changes source database constraints."""

    def __init__(self, service: Any) -> None:
        self.service = service

    def _validate(
        self, session: Any, ds_id: int, kind: str, values: Dict[str, Any]
    ) -> None:
        required = {
            "entries": ["entry_type", "target_id", "entry_name"],
            "metrics": ["metric_name", "formula"],
            "examples": ["question", "sql_text"],
            "relations": [
                "left_table_id",
                "left_column_id",
                "right_table_id",
                "right_column_id",
                "join_condition",
            ],
            "rules": ["rule_name", "rule_type", "rule_definition"],
        }[kind]
        for key in required:
            value = values.get(key)
            if (
                value is None
                or value == ""
                or (isinstance(value, str) and not value.strip())
            ):
                raise ValueError(f"{key} is required")
        if kind == "entries":
            if values["entry_type"] not in {"table", "column"}:
                raise ValueError("entry_type must be table or column")
            model = (
                SemTableEntity if values["entry_type"] == "table" else SemColumnEntity
            )
            target = session.get(model, values["target_id"])
            if not target or target.ds_id != ds_id or target.status != "active":
                raise ValueError("target must be active and belong to this space")
        if kind == "metrics" and values.get("metric_type", "atomic") not in {
            "atomic",
            "derived",
        }:
            raise ValueError("metric_type must be atomic or derived")
        if kind == "relations":
            for side in ("left", "right"):
                table = session.get(SemTableEntity, values[f"{side}_table_id"])
                column = session.get(SemColumnEntity, values[f"{side}_column_id"])
                if (
                    not table
                    or table.ds_id != ds_id
                    or table.status != "active"
                    or not column
                    or column.ds_id != ds_id
                    or column.table_id != table.id
                    or column.status != "active"
                ):
                    raise ValueError(
                        f"{side} field must belong to its active table in this space"
                    )
        if "status" in values:
            allowed = (
                {"draft", "verified"}
                if kind == "examples"
                else {"draft", "active", "inactive"}
                if kind == "relations"
                else {"active", "inactive"}
            )
            if values["status"] not in allowed:
                raise ValueError(f"status must be one of {sorted(allowed)}")
        if kind == "rules" and (
            not isinstance(values.get("priority", 100), int)
            or not 0 <= values.get("priority", 100) <= 10000
        ):
            raise ValueError("priority must be an integer between 0 and 10000")
        for key in JSON_FIELDS.intersection(values):
            if values[key] is not None and not isinstance(values[key], list):
                # Existing rows are encoded JSON; update validation only sees
                # decoded/new values for these fields.
                if not isinstance(values[key], str):
                    raise ValueError(f"{key} must be a list")
            if (
                key in {"synonyms", "dimensions", "linked_tables"}
                and isinstance(values[key], list)
                and any(not isinstance(item, str) for item in values[key])
            ):
                raise ValueError(f"{key} must contain names as strings")

    def save(
        self,
        ds_id: int,
        kind: str,
        payload: Dict[str, Any],
        asset_id: int | None = None,
    ) -> Dict[str, Any]:
        if kind not in ASSETS:
            raise LookupError("unknown semantic asset type")
        if not self.service.get_space(ds_id):
            raise LookupError("semantic space not found")
        model, fields = ASSETS[kind]
        # Ignore attribution supplied by clients; maintenance is always manual.
        unknown = set(payload) - fields - {"user", "source", "provenance", "suite_id"}
        if unknown:
            raise ValueError(f"unsupported fields: {sorted(unknown)}")
        session = self.service._ds_dao.get_raw_session()
        session.expire_on_commit = False
        try:
            row = (
                session.get(model, asset_id)
                if asset_id is not None
                else model(ds_id=ds_id)
            )
            if not row or row.ds_id != ds_id or row.status == "deleted":
                raise LookupError("semantic asset not found in this space")
            updates = {key: value for key, value in payload.items() if key in fields}
            values = {**filters_to_dict(row, list(fields)), **updates}
            if values.get("priority") is None:
                values["priority"] = 100
            if values.get("metric_type") is None:
                values["metric_type"] = "atomic"
            if values.get("status") is None:
                values.pop("status", None)
            self._validate(session, ds_id, kind, values)
            for key, value in updates.items():
                if key in JSON_FIELDS:
                    if value is not None and not isinstance(value, list):
                        raise ValueError(f"{key} must be a list")
                    value = dump_json(value)
                setattr(row, key, value)
            if kind in {"entries", "metrics"}:
                row.status = "draft"
                if kind == "entries":
                    row.version = (row.version or 0) + 1
            if kind == "examples":
                row.source = "manual"
                row.status = updates.get("status", "draft")
            else:
                row.provenance = "manual"
            if kind == "relations":
                row.relation_type = "manual"
                row.confidence = 1.0
                row.status = updates.get("status", row.status or "active")
            if asset_id is None:
                session.add(row)
            session.commit()
            self._invalidate(ds_id, kind, row)
            result = {"id": row.id, "status": row.status}
            if kind == "metrics":
                result["metric_name"] = row.metric_name
            return result
        except IntegrityError as exc:
            session.rollback()
            raise ValueError(
                "an asset with this name already exists in this space"
            ) from exc
        finally:
            session.close()

    def delete(self, ds_id: int, kind: str, asset_id: int) -> Dict[str, Any]:
        if kind not in ASSETS:
            raise LookupError("unknown semantic asset type")
        model, _ = ASSETS[kind]
        session = self.service._ds_dao.get_raw_session()
        try:
            row = session.get(model, asset_id)
            if not row or row.ds_id != ds_id:
                raise LookupError("semantic asset not found in this space")
            row.status = "deleted"
            session.commit()
            self._invalidate(ds_id, kind, row)
            return {"id": asset_id, "status": "deleted"}
        finally:
            session.close()

    def _invalidate(self, ds_id: int, kind: str, row: Any) -> None:
        prefix = {
            "entries": "col" if getattr(row, "entry_type", "") == "column" else "tbl",
            "metrics": "met",
            "examples": "ex",
        }.get(kind)
        if prefix:
            space = self.service.get_space(ds_id)
            self.service._publisher.remove(space["space_name"], [f"{prefix}_{row.id}"])
