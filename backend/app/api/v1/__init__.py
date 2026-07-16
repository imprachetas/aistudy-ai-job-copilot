from fastapi import APIRouter

from app.api.v1.routes.auth          import router as auth_router
from app.api.v1.routes.ingestion     import router as ingestion_router
from app.api.v1.routes.profile       import router as profile_router
from app.api.v1.routes.jobs          import router as jobs_router
from app.api.v1.routes.applications  import router as applications_router
from app.api.v1.routes.pipeline      import router as pipeline_router
from app.api.v1.routes.notifications import router as notifications_router
from app.api.v1.routes.telegram      import router as telegram_router
from app.api.v1.routes.scheduler     import router as scheduler_router
from app.api.v1.routes.config        import router as config_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(ingestion_router)
api_router.include_router(profile_router)
api_router.include_router(jobs_router)
api_router.include_router(applications_router)
api_router.include_router(pipeline_router)
api_router.include_router(notifications_router)
api_router.include_router(telegram_router)
api_router.include_router(scheduler_router)
api_router.include_router(config_router)