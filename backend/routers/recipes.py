"""Saved recipe definitions for bundles of existing media jobs.

Each recipe step maps to one operation already supported by the SQS worker.
The website applies compatible steps to each uploaded source file and submits
ordinary /tasks jobs; recipes do not introduce a second execution system.
"""

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from db.client import database
from jobs import job_adapter
from routers.auth import User, get_current_user

router = APIRouter(prefix="/recipes", tags=["recipes"])

RecipeStepType = Literal[
    "image_resize",
    "trim",
    "video_quality",
    "format_converter",
]

BUILTIN_RECIPES = [
    {
        "id": "event-publishing-pack",
        "name": "Event Publishing Pack",
        "description": "Create useful image and video versions for sharing an event.",
        "steps": [
            {"type": "image_resize", "params": {"width": 1080, "height": 1080}},
            {"type": "format_converter", "params": {"output_format": "webp"}},
            {"type": "video_quality", "params": {"resolution": "1080p"}},
        ],
        "is_builtin": True,
    }
]

EXPECTED_PARAMS = {
    "image_resize": {"width", "height"},
    "trim": {"start_seconds", "end_seconds"},
    "video_quality": {"resolution"},
    "format_converter": {"output_format"},
}


class RecipeStep(BaseModel):
    type: RecipeStepType
    params: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_operation(self):
        expected = EXPECTED_PARAMS[self.type]
        supplied = set(self.params)
        if supplied != expected:
            missing = expected - supplied
            extra = supplied - expected
            details = []
            if missing:
                details.append(f"missing parameters: {', '.join(sorted(missing))}")
            if extra:
                details.append(f"unexpected parameters: {', '.join(sorted(extra))}")
            raise ValueError(f"Invalid {self.type} recipe step ({'; '.join(details)})")

        if self.type == "format_converter":
            output_format = self.params["output_format"]
            image_formats = {"jpg", "png", "webp"}
            video_formats = {"mp4", "mov", "avi", "webm"}
            if not isinstance(output_format, str):
                raise ValueError("output_format must be a string")
            if output_format in image_formats:
                input_format = "png" if output_format == "jpg" else "jpg"
            elif output_format in video_formats:
                input_format = "mov" if output_format == "mp4" else "mp4"
            else:
                raise ValueError("Unsupported output format")
            validated = job_adapter.validate_python(
                {
                    "type": self.type,
                    "file_url": "uploads/recipe-check/input",
                    "input_format": input_format,
                    "output_format": output_format,
                }
            )
            self.params = {"output_format": validated.output_format}
        else:
            validated = job_adapter.validate_python(
                {
                    "type": self.type,
                    "file_url": "uploads/recipe-check/input",
                    **self.params,
                }
            )
            if self.type == "image_resize" and (validated.width < 1 or validated.height < 1):
                raise ValueError("Resize dimensions must be at least 1 pixel")
            if self.type == "trim" and (
                validated.start_seconds < 0
                or validated.end_seconds <= validated.start_seconds
            ):
                raise ValueError("Trim end must be after a non-negative start")
            self.params = {
                key: value
                for key, value in validated.model_dump().items()
                if key not in {"type", "file_url"}
            }
        return self


class RecipeDefinition(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=300)
    steps: list[RecipeStep] = Field(min_length=1, max_length=8)


def _recipe_response(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row.get("description") or "",
        "steps": row["steps"],
        "is_builtin": False,
        "created_at": row.get("created_at"),
    }


@router.get("")
def list_recipes(current_user: User = Depends(get_current_user)):
    response = (
        database.table("recipes")
        .select("id, name, description, steps, created_at")
        .eq("user_id", current_user.id)
        .order("created_at", desc=False)
        .execute()
    )
    return {
        "recipes": BUILTIN_RECIPES + [_recipe_response(row) for row in response.data]
    }


@router.post("")
def create_recipe(
    recipe: RecipeDefinition,
    current_user: User = Depends(get_current_user),
):
    response = (
        database.table("recipes")
        .insert(
            {
                "user_id": current_user.id,
                "name": recipe.name,
                "description": recipe.description,
                "steps": [step.model_dump() for step in recipe.steps],
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        .execute()
    )
    return {"recipe": _recipe_response(response.data[0])}


@router.put("/{recipe_id}")
def update_recipe(
    recipe_id: str,
    recipe: RecipeDefinition,
    current_user: User = Depends(get_current_user),
):
    if any(item["id"] == recipe_id for item in BUILTIN_RECIPES):
        raise HTTPException(status_code=400, detail="Built-in recipes are read-only")
    response = (
        database.table("recipes")
        .update(
            {
                "name": recipe.name,
                "description": recipe.description,
                "steps": [step.model_dump() for step in recipe.steps],
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        .eq("id", recipe_id)
        .eq("user_id", current_user.id)
        .select("id, name, description, steps, created_at")
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=404, detail="Recipe not found")
    return {"recipe": _recipe_response(response.data[0])}


@router.delete("/{recipe_id}")
def delete_recipe(
    recipe_id: str,
    current_user: User = Depends(get_current_user),
):
    if any(item["id"] == recipe_id for item in BUILTIN_RECIPES):
        raise HTTPException(status_code=400, detail="Built-in recipes cannot be deleted")
    response = (
        database.table("recipes")
        .delete()
        .eq("id", recipe_id)
        .eq("user_id", current_user.id)
        .select("id")
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=404, detail="Recipe not found")
    return {"message": "Recipe deleted"}
