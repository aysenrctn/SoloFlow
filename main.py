from fastapi import FastAPI
from decision_engine import Transaction, analyze_transaction, AnalysisResult
import json
import os

SAVINGS_FILE = "savings.json"

def get_total_savings():
    if os.path.exists(SAVINGS_FILE):
        with open(SAVINGS_FILE, "r", encoding="utf-8") as f:
            return json.load(f).get("total_savings", 0.0)
    return 0.0

def add_to_savings(amount):
    total = get_total_savings() + amount
    with open(SAVINGS_FILE, "w", encoding="utf-8") as f:
        json.dump({"total_savings": round(total, 2)}, f)
    return round(total, 2)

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
    
    # Toplam birikimi güncelle ve sonuca ekle
    total = add_to_savings(result.deduction_amount)
    result.total_savings_so_far = total
    
    return result
