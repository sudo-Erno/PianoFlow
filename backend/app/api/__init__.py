from fastapi import APIRouter

from .routes import admin_recipes, executions, health, me, recipes, uploads

api_router = APIRouter(prefix="/api/v1")
for _m in (health, me, recipes, uploads, executions, admin_recipes):
    api_router.include_router(_m.router)
