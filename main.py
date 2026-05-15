from fastapi import FastAPI
from database import engine, Base
import models

# Uygulama başlarken veritabanı tablolarını oluştur
Base.metadata.create_all(bind=engine)

app = FastAPI(title="SoloFlow API")

@app.get("/")
def read_root():
    return {
        "mesaj": "SoloFlow API başarıyla çalışıyor! 🚀",
        "durum": "aktif"
    }

@app.get("/api/health")
def health_check():
    return {"status": "ok"}
