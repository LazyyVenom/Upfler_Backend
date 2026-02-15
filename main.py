from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes.v1 import (
    users,
    auth
)

app = FastAPI(title="Lore Of Ambition - API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(users.router)
app.include_router(auth.router)

@app.get("/")
def root():
    return {"message":"Welcome to LoreOfAmbition API"}