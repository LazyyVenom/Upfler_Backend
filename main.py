from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
app = FastAPI(title="Lore Of Ambition - API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {"message":"Welcome to LoreOfAmbition API"}