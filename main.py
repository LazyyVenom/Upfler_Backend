from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def read_root():
    return {"status": "FastAPI is working"}

@app.get("/health")
def health_check():
    return {"status": "healthy"}