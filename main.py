# Imports here
from fastapi import FastAPI

# Import Routers
from api.v1.endpoints.users import users_router

app = FastAPI()

# Include Routers
app.include_router(users_router)


@app.get("/")
def read_root():
    return {"status": "Welcome to Lore Of Ambition API"}

@app.get("/health")
def health_check():
    return {"status": "healthy"}