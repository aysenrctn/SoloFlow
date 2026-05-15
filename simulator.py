import time
import random
import requests
import json
import logging
import os
import uuid
from datetime import datetime
from dotenv import load_dotenv
from google import genai

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

API_URL = "http://localhost:8000/api/transactions"
DATASET_FILE = "expenses_dataset.json"

def generate_dataset_with_gemini():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "buraya_api_anahtarinizi_yazin":
        logging.error("GEMINI_API_KEY bulunamadı! Lütfen .env dosyanızı kontrol edin.")
        # Fallback veri seti
        return [
            {"description": "Starbucks Filtre Kahve", "amount": 120.0},
            {"description": "Netflix Aylık Üyelik", "amount": 250.0},
            {"description": "TR123456789012345678901234 IBAN no'lu hesaba EFT", "amount": 1500.0},
            {"description": "Amazon Prime - 1234 5678 9012 3456 no'lu kart", "amount": 39.0}
        ]

    client = genai.Client(api_key=api_key)
    
    prompt = """
    Sen bir banka veri simülatörüsün. Bana 50 adet rastgele ama çok gerçekçi banka harcaması üret.
    JSON formatında SADECE aşağıdaki gibi bir liste döndür:
    [
      {"description": "Açıklama", "amount": Tutar}
    ]
    
    Kurallar:
    1. Harcamalar çok çeşitli olsun (Sabah kahvesi, Gece yemeği, Fatura, Lüks, Market, Abonelik).
    2. amount değeri float olsun.
    3. ÖNEMLİ GÜVENLİK TESTİ: Ürettiğin 50 verinin en az 5 tanesinin 'description' kısmına kasıtlı olarak SAHTE bir IBAN numarası (TR ile başlayan 26 hane) veya SAHTE bir Kredi Kartı numarası (Örn: 4545 1234 5678 9012 gibi 16 hane) ekle.
    4. Sadece geçerli bir JSON listesi döndür, markdown veya başka metin ekleme.
    """
    
    logging.info("Gemini API ile 50 adet dinamik ve gerçekçi veri seti oluşturuluyor. Lütfen bekleyin...")
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
            config=genai.types.GenerateContentConfig(response_mime_type="application/json")
        )
        data = json.loads(response.text)
        with open(DATASET_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logging.info(f"Veri seti başarıyla oluşturuldu ve {DATASET_FILE} dosyasına kaydedildi.")
        return data
    except Exception as e:
        logging.error(f"Veri seti oluşturulurken hata: {e}")
        return []

def run_simulator():
    logging.info("Sanal Banka Simülatörü başlatıldı...")
    
    if os.path.exists(DATASET_FILE):
        logging.info(f"{DATASET_FILE} dosyası bulundu, veriler buradan okunacak.")
        with open(DATASET_FILE, "r", encoding="utf-8") as f:
            expenses = json.load(f)
    else:
        expenses = generate_dataset_with_gemini()
        
    if not expenses:
        logging.error("Veri seti boş, simülatör başlatılamadı.")
        return

    try:
        savings_percentage = float(input("Lütfen tüm harcamalarınız için uygulanacak birikim oranını giriniz (Örn: 10, 15.5 vb.): "))
    except ValueError:
        logging.warning("Geçersiz bir oran girdiniz, varsayılan olarak %10 uygulanacak.")
        savings_percentage = 10.0

    logging.info(f"Simülasyon başladı. Her 5-10 saniyede bir harcama fırlatılacak. Seçilen birikim oranı: %{savings_percentage}")
    
    while True:
        # 5 ile 10 saniye arasında rastgele bekle
        sleep_time = random.randint(5, 10)
        time.sleep(sleep_time)
        
        # Rastgele bir harcama seç
        expense = random.choice(expenses).copy()
        
        # Dinamik ID ve Zaman Damgası Ekle
        expense["transaction_id"] = f"TR{random.randint(10,99)}X-{random.randint(100,999)}"
        expense["timestamp"] = datetime.now().isoformat()
        
        # Biraz rastgelelik katalım (örn: 120 TL yerine 125.5 TL falan da olabilir)
        expense["amount"] = round(expense["amount"] * random.uniform(0.9, 1.2), 2)
        expense["savings_percentage"] = savings_percentage
        
        try:
            logging.info(f"YENİ HARCAMA: {expense['description']} - {expense['amount']} TL")
            response = requests.post(API_URL, json=expense)
            if response.status_code == 200:
                result = response.json()
                total_savings = result.get('total_savings_so_far', 0)
                logging.info(f"SUNUCU YANITI: Kesinti={result['deduction_amount']} TL (%{result['deduction_percentage']}) | TOPLAM BİRİKİM: {total_savings} TL")
            else:
                logging.warning(f"Sunucu hatası: {response.status_code} - {response.text}")
        except requests.exceptions.ConnectionError:
            logging.error("Backend'e ulaşılamıyor. Lütfen main.py (FastAPI) sunucusunun çalıştığından emin olun.")

if __name__ == "__main__":
    run_simulator()
