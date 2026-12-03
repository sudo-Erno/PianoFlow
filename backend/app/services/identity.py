from __future__ import annotations

from dataclasses import dataclass

PERMISSIONS = {
    # ADR-0017: el operador también crea, prueba y publica recetas de su sector.
    "operator": ["recipes:read", "executions:create", "executions:read_own", "recipes:admin"],
    "admin": ["recipes:read", "executions:create", "executions:read_own", "executions:read_sector", "recipes:admin"],
    "auditor": ["recipes:read", "executions:read_sector"],
}


@dataclass(frozen=True)
class CurrentUser:
    id: str
    username: str
    display_name: str
    role: str
    sector_id: str
    sector_code: str
    sector_name: str

    @property
    def can_execute(self) -> bool:
        return self.role in ("operator", "admin")

    @property
    def can_author(self) -> bool:
        return "recipes:admin" in PERMISSIONS[self.role]

    @property
    def sees_sector(self) -> bool:
        return self.role in ("admin", "auditor")

    @property
    def permissions(self) -> list[str]:
        return PERMISSIONS[self.role]
