import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import auth, bundles, recipes, tasks

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
@app.get("/")
def home():
    return {"status": "backend running"}
    
@app.get("/api/message")
def get_message():
    return {"message": "Hello from FastAPI 🚀"}

app.include_router(auth.router)
app.include_router(tasks.router)
app.include_router(bundles.router)
app.include_router(recipes.router)
