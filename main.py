from fastapi import FastAPI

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
