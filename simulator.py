import time
import random
import requests
import json
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

API_URL = "http://localhost:8000/api/transactions"

EXPENSES = [
    {"description": "Starbucks Filtre Kahve", "amount": 120.0},
    {"description": "Netflix Aylık Üyelik", "amount": 250.0},
    {"description": "Migros Market Alışverişi", "amount": 850.0},
    {"description": "Steam Oyun Satın Alım", "amount": 450.0},
    {"description": "Turkcell Fatura Ödemesi", "amount": 300.0},
    {"description": "Rastgele Restoran Yemeği", "amount": 550.0},
    {"description": "Kahve Dünyası Latte", "amount": 140.0},
    {"description": "Spotify Premium", "amount": 60.0}
]

def run_simulator():
    logging.info("Sanal Banka Simülatörü başlatıldı... (Her 5-10 saniyede bir harcama fırlatılacak)")
    while True:
        # 5 ile 10 saniye arasında rastgele bekle
        sleep_time = random.randint(5, 10)
        time.sleep(sleep_time)
        
        # Rastgele bir harcama seç
        expense = random.choice(EXPENSES)
        # Biraz rastgelelik katalım (örn: 120 TL yerine 125.5 TL falan da olabilir)
        expense["amount"] = round(expense["amount"] * random.uniform(0.9, 1.2), 2)
        
        try:
            logging.info(f"YENİ HARCAMA: {expense['description']} - {expense['amount']} TL")
            response = requests.post(API_URL, json=expense)
            if response.status_code == 200:
                result = response.json()
                logging.info(f"SUNUCU YANITI: Kategori={result['category']}, Kesinti={result['deduction_amount']} TL (%{result['deduction_percentage']})")
            else:
                logging.warning(f"Sunucu hatası: {response.status_code} - {response.text}")
        except requests.exceptions.ConnectionError:
            logging.error("Backend'e ulaşılamıyor. Lütfen main.py (FastAPI) sunucusunun çalıştığından emin olun.")

if __name__ == "__main__":
    run_simulator()
