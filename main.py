from fastapi import FastAPI
from decision_engine import Transaction, analyze_transaction, AnalysisResult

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

@app.post("/api/transactions", response_model=AnalysisResult)
def process_transaction(transaction: Transaction):
    # Gelen harcamayı kural motoruna gönder ve analiz sonucunu al
    result = analyze_transaction(transaction)
    
    # İleride burada sonucun veritabanına kaydedilmesi işlemleri yapılacak
    # Şimdilik sadece dönüyoruz
    
    return result
