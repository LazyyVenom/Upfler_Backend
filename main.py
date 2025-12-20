from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def read_root():
    return {"status": "Welcome to Lore Of Ambition API"}

@app.get("/health")
def health_check():
    return {"status": "healthy"}