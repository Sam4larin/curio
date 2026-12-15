from fastapi import FastAPI

app = FastAPI(
    title="Curio",
    description="A personal daily discovery and learning platform.",
    version="0.1.0"
)


@app.get("/")
def home():
    return {
        "application": "Curio",
        "message": "Welcome to Curio!",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }