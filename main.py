from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi_pagination import add_pagination
from starlette.middleware.sessions import SessionMiddleware
from app.configs.config import settings
from app.routes.v1 import users, auth, google_auth, xp, tasks, goals, categories
from app.routes.v1.habits import templates, user_habits
from app.routes.v1.bff import users_profile
from app.routes.v1.social import follows
from app.routes.v1.analysis import habits_stats
from app.routes.v1.habits import habit_logs

app = FastAPI(
    title="Lore Of Ambition - API",
    version="0.1.0",
)
add_pagination(app)

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SESSION_SECRET_KEY.get_secret_value(),
    https_only=False,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(users.router)
app.include_router(auth.router)
app.include_router(google_auth.router)
app.include_router(xp.router)
app.include_router(tasks.router)
app.include_router(goals.router)
app.include_router(templates.router)
app.include_router(user_habits.router)
app.include_router(categories.router)
app.include_router(users_profile.router)
app.include_router(follows.router)
app.include_router(habits_stats.router)
app.include_router(habit_logs.router)


@app.get("/")
def root():
    return {"message": "Welcome to LoreOfAmbition API"}
