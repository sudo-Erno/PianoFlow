from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class RecipeErrorDetail(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: str
    code: str
    message: str  # español, para administradores (técnico: usa ids)
    message_es: str = ""  # español legible: usa los labels de pasos/fuentes cuando existen


class RecipeDefinitionError(Exception):
    def __init__(self, errors: list[RecipeErrorDetail]) -> None:
        self.errors = errors
        super().__init__("; ".join(f"{e.path}: {e.message}" for e in errors[:5]))
