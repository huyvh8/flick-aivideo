from fastapi import APIRouter
from app.api.v1.endpoints import auth, hosovimo, omnichannel, projects, render, scenes, tiktok

api_router = APIRouter()

api_router.include_router(hosovimo.router, prefix="/hosovimo", tags=["Hồ Sơ Vĩ Mô Studio"])
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(projects.router, prefix="/projects", tags=["Projects"])
api_router.include_router(scenes.router, prefix="/scenes", tags=["Scenes"])
api_router.include_router(render.router, prefix="/render", tags=["Render"])
api_router.include_router(tiktok.router, prefix="/tiktok", tags=["TikTok"])
api_router.include_router(omnichannel.router, prefix="/omnichannel", tags=["Omnichannel & Affiliate"])
