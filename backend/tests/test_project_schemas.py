"""Unit tests for project Pydantic v2 schemas."""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.db.base import Project
from app.modules.projects.schemas import ProjectCreate, ProjectResponse, ProjectUpdate


def test_project_create_valid_and_name_trimming() -> None:
    """ProjectCreate accepts valid input and trims surrounding name whitespace."""
    payload = ProjectCreate(name="  INDEX_0 Core  ", description="Primary repository")

    assert payload.name == "INDEX_0 Core"
    assert payload.description == "Primary repository"


@pytest.mark.parametrize("bad_name", ["", "   ", "\t\n"])
def test_project_create_rejects_empty_or_whitespace_name(bad_name: str) -> None:
    """ProjectCreate rejects empty and whitespace-only names."""
    with pytest.raises(ValidationError):
        ProjectCreate(name=bad_name)


def test_project_create_name_length_boundaries() -> None:
    """ProjectCreate accepts 1 and 255 characters after trimming and rejects over 255."""
    min_name = ProjectCreate(name="a")
    assert min_name.name == "a"

    max_name = ProjectCreate(name=f"  {'x' * 255}  ")
    assert max_name.name == "x" * 255

    with pytest.raises(ValidationError):
        ProjectCreate(name="x" * 256)


def test_project_create_optional_normalized_and_null_description() -> None:
    """ProjectCreate treats description as optional, trims it, and allows explicit None."""
    omitted = ProjectCreate(name="No Desc")
    assert omitted.description is None

    trimmed = ProjectCreate(name="With Desc", description="  Security analysis service  ")
    assert trimmed.description == "Security analysis service"

    whitespace_only = ProjectCreate(name="Blank Desc", description="   ")
    assert whitespace_only.description is None

    explicit_null = ProjectCreate(name="Null Desc", description=None)
    assert explicit_null.description is None


@pytest.mark.parametrize(
    "extra_payload",
    [
        {"name": "Valid", "unknown_field": "x"},
        {"name": "Valid", "id": str(uuid.uuid4())},
        {"name": "Valid", "organization_id": str(uuid.uuid4())},
        {"name": "Valid", "created_at": datetime.now(UTC).isoformat()},
    ],
)
def test_project_create_rejects_unknown_and_system_fields(
    extra_payload: dict[str, object],
) -> None:
    """ProjectCreate rejects extra, ownership, and system-managed fields."""
    with pytest.raises(ValidationError):
        ProjectCreate.model_validate(extra_payload)


def test_project_update_valid_partial_updates_and_model_fields_set() -> None:
    """ProjectUpdate tracks supplied vs omitted fields via model_fields_set."""
    only_name = ProjectUpdate(name="  Renamed Project  ")
    assert only_name.name == "Renamed Project"
    assert only_name.description is None
    assert only_name.model_fields_set == {"name"}

    only_desc = ProjectUpdate(description="  Updated notes  ")
    assert only_desc.name is None
    assert only_desc.description == "Updated notes"
    assert only_desc.model_fields_set == {"description"}

    clear_desc = ProjectUpdate.model_validate({"description": None})
    assert clear_desc.name is None
    assert clear_desc.description is None
    assert clear_desc.model_fields_set == {"description"}


def test_project_update_rejects_empty_null_name_invalid_name_and_extras() -> None:
    """ProjectUpdate rejects empty payloads, explicit null/blank/oversized name, and extras."""
    with pytest.raises(ValidationError):
        ProjectUpdate()

    with pytest.raises(ValidationError):
        ProjectUpdate.model_validate({"name": None})

    with pytest.raises(ValidationError):
        ProjectUpdate(name="   ")

    with pytest.raises(ValidationError):
        ProjectUpdate(name="x" * 256)

    with pytest.raises(ValidationError):
        ProjectUpdate.model_validate({"name": "Valid", "organization_id": str(uuid.uuid4())})


def test_project_response_from_orm_attributes() -> None:
    """ProjectResponse serializes from a Project ORM object."""
    now = datetime.now(UTC)
    project = Project(
        id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        name="Scanner Engine",
        description="Static analysis core",
        created_at=now,
    )

    resp = ProjectResponse.model_validate(project)
    assert resp.id == project.id
    assert resp.organization_id == project.organization_id
    assert resp.name == "Scanner Engine"
    assert resp.description == "Static analysis core"
    assert resp.created_at == now
