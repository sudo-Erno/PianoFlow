"""Errores de dominio con código estable (api-contract §2). Los servicios no conocen FastAPI."""

from __future__ import annotations

from typing import Any

SAFE_MESSAGES = {
    "BAD_REQUEST": "La solicitud no es válida.",
    "UNAUTHENTICATED": "Necesitás iniciar sesión.",
    "FORBIDDEN": "No tenés permiso para realizar esta acción.",
    "RECIPE_NOT_FOUND": "No encontramos ese proceso.",
    "UPLOAD_NOT_FOUND": "No encontramos ese archivo cargado.",
    "EXECUTION_NOT_FOUND": "No encontramos esa ejecución.",
    "ARTIFACT_NOT_FOUND": "No encontramos ese archivo para descargar.",
    "PREVIEW_UNAVAILABLE": "No pudimos abrir la vista previa del resultado.",
    "RECIPE_VERSION_MISMATCH": "La versión del proceso cambió. Volvé a cargar los archivos.",
    "IDEMPOTENCY_CONFLICT": "Esta solicitud ya se usó con otros datos.",
    "UPLOAD_EXPIRED": "El archivo cargado venció. Volvé a cargarlo.",
    "EXECUTION_EXPIRED": "Los resultados ya no están disponibles.",
    "FILE_TOO_LARGE": "El archivo supera el tamaño permitido.",
    "FILE_NOT_XLSX": "El archivo no es un libro de Excel .xlsx.",
    "FILE_HAS_MACROS": "El archivo contiene macros, que no están admitidas.",
    "FILE_CORRUPT": "No se pudo abrir el archivo Excel.",
    "TOO_MANY_SHEETS": "El archivo tiene más hojas de las permitidas.",
    "TOO_MANY_COLUMNS": "La hoja supera el máximo de 200 columnas.",
    "SHEET_NOT_FOUND": "No encontramos la hoja seleccionada.",
    "HEADER_NOT_FOUND": "No encontramos encabezados en la fila indicada.",
    "VALIDATION_ERROR": "Hay datos inválidos en la solicitud.",
    "INPUT_MISSING": "Falta cargar un archivo requerido.",
    "UPLOAD_INVALID": "Un archivo cargado tiene errores. Reemplazalo para continuar.",
    "TOO_MANY_ACTIVE_EXECUTIONS": "Tenés demasiadas ejecuciones en curso. Esperá a que terminen.",
    "TOO_MANY_ACTIVE_UPLOADS": "Tenés demasiados archivos cargados sin usar. Esperá a que venzan o procesá los actuales.",
    "QUEUE_UNAVAILABLE": "No pudimos iniciar el procesamiento. Probá de nuevo en unos minutos.",
    "INTERNAL_ERROR": "Ocurrió un error inesperado. Si persiste, informá el código de soporte.",
    "RECIPE_INVALID": "La definición del proceso tiene errores. Revisá los campos marcados.",
    "RECIPE_VERSION_IMMUTABLE": "Esa versión ya no se puede modificar.",
    "RECIPE_ID_TAKEN": "Ya existe un proceso con ese identificador.",
    "EDIT_CONFLICT": "Otra persona modificó el borrador. Recargá para ver los cambios.",
    "DRAFT_EXISTS": "Ya hay un borrador en edición para este proceso.",
    "PUBLISH_REQUIREMENTS_NOT_MET": "Todavía no se puede publicar: falta una prueba exitosa o hay errores.",
    "TEST_IN_PROGRESS": "Hay una prueba en curso para este borrador. Esperá a que termine.",
    "TOO_MANY_FILES": "Cargaste más archivos de los permitidos para esta fuente.",
    "NOT_FOUND": "No encontramos lo que buscás.",
}


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        details: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.details = details or []
        self.headers = headers or {}

    @property
    def message(self) -> str:
        return SAFE_MESSAGES.get(self.code, SAFE_MESSAGES["INTERNAL_ERROR"])


def not_found(code: str) -> ApiError:
    return ApiError(404, code)
