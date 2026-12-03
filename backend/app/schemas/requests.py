from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class ExecutionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipe_id: str = Field(min_length=1, max_length=64)
    recipe_version: int = Field(ge=1)
    # {input_id: upload_id | [upload_id, ...]}; la lista solo vale para entradas con `multiple`
    uploads: dict[str, str | Annotated[list[str], Field(min_length=1, max_length=50)]] = Field(min_length=1, max_length=20)
    idempotency_key: str = Field(pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
    mode: Literal["run", "test"] = "run"


class RecipeDefinitionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    definition: dict | list | str | int | float | bool | None  # la forma se valida en el servicio (422 RECIPE_INVALID)


class NewVersionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_version: int | None = Field(None, ge=1)
