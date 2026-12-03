"""Motor de recetas de PianoFlow (puro: sin HTTP, DB ni colas). API pública en este módulo."""

from .issues import Issue, IssueCode, Severity
from .recipes.admin_messages import explain_recipe_errors
from .recipes.errors import RecipeDefinitionError, RecipeErrorDetail
from .recipes.executor import recipe_sha256, run_recipe, validate_input, validate_inputs
from .recipes.loader import load_recipe
from .recipes.registry import ALLOWED_OPS
from .recipes.schema import Recipe
from .types import (
    ArtifactFile,
    ArtifactKind,
    FileValidationStatus,
    Headline,
    InputFileReport,
    InputValidationReport,
    JoinMetric,
    JoinStats,
    Limits,
    Metrics,
    Period,
    RunContext,
    RunResult,
    RunStatus,
)

__all__ = [
    "ALLOWED_OPS",
    "ArtifactFile",
    "ArtifactKind",
    "FileValidationStatus",
    "Headline",
    "InputFileReport",
    "InputValidationReport",
    "Issue",
    "IssueCode",
    "JoinMetric",
    "JoinStats",
    "Limits",
    "Metrics",
    "Period",
    "Recipe",
    "RecipeDefinitionError",
    "RecipeErrorDetail",
    "RunContext",
    "RunResult",
    "RunStatus",
    "Severity",
    "explain_recipe_errors",
    "load_recipe",
    "recipe_sha256",
    "run_recipe",
    "validate_input",
    "validate_inputs",
]
