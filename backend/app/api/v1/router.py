"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import admin, auth, conversations, documents, health, search, workspaces

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(workspaces.router)
api_v1_router.include_router(documents.router)
api_v1_router.include_router(search.router)
api_v1_router.include_router(conversations.router)
api_v1_router.include_router(admin.router)
