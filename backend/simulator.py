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

load_dotenv(".env")

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

API_URL = "http://localhost:8000/api/transactions"
DATASET_FILE = "data/expenses_dataset.json"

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

    # Auth: Register/Login
    BASE_URL = "http://localhost:8000"
    username = "testuser"
    password = "testpassword123"
    
    try:
        # Register (KYC bilgileriyle)
        requests.post(f"{BASE_URL}/api/register", json={
            "username": username,
            "password": password,
            "first_name": "Ayşe",
            "last_name": "Test",
            "tc_no": "12345678901",
            "birth_date": "1998-03-15",
            "phone_number": "+905551234567",
            "email": "ayse.test@soloflow.dev",
            "target_investment_iban": "TR330006100519786457841326",
            "kvkk_approved": True
        })
        # Login
        login_resp = requests.post(f"{BASE_URL}/api/login", data={"username": username, "password": password})
        login_resp.raise_for_status()
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        logging.info(f"Kullanıcı girişi başarılı. Token alındı.")
    except Exception as e:
        logging.error(f"Kimlik doğrulama hatası: {e}")
        return

    # Ayarları (Yüzdelik) Belirle
    try:
        savings_percentage = float(input("Lütfen tüm harcamalarınız için uygulanacak birikim oranını giriniz (Örn: 10, 15.5 vb.): "))
    except ValueError:
        logging.warning("Geçersiz bir oran girdiniz, varsayılan olarak %10 uygulanacak.")
        savings_percentage = 10.0

    try:
        requests.put(f"{BASE_URL}/api/settings", json={"savings_percentage": savings_percentage}, headers=headers)
        logging.info(f"Birikim oranı güncellendi: %{savings_percentage}")
    except Exception as e:
        logging.error(f"Ayarlar güncellenemedi: {e}")

    logging.info(f"Simülasyon başladı. Her 5-10 saniyede bir harcama fırlatılacak.")
    
    while True:
        sleep_time = random.randint(5, 10)
        time.sleep(sleep_time)
        
        expense = random.choice(expenses).copy()
        transaction_id = f"TR{random.randint(10,99)}X-{random.randint(100,999)}"
        amount = round(expense["amount"] * random.uniform(0.9, 1.2), 2)
        
        payload = {
            "description": expense["description"],
            "amount": amount,
            "transaction_id": transaction_id
        }
        
        try:
            logging.info(f"YENİ HARCAMA: {expense['description']} - {amount} TL")
            response = requests.post(f"{BASE_URL}/api/transactions", json=payload, headers=headers)
            if response.status_code == 200:
                task_id = response.json()["task_id"]
                
                # Polling for background task
                while True:
                    status_resp = requests.get(f"{BASE_URL}/api/transactions/status/{task_id}")
                    if status_resp.status_code == 200:
                        status_data = status_resp.json()
                        if status_data["status"] == "Tamamlandı":
                            res = status_data["result"]
                            logging.info(f"SUNUCU YANITI: Kesinti={res['deduction_amount']} TL (%{res['deduction_percentage']}) | TOPLAM BİRİKİM: {res['total_savings_so_far']} TL")
                            break
                        elif status_data["status"] == "Hata":
                            logging.error(f"Arka plan işlem hatası: {status_data['result']}")
                            break
                    time.sleep(0.5)
            else:
                logging.warning(f"Sunucu hatası: {response.status_code} - {response.text}")
        except requests.exceptions.ConnectionError:
            logging.error("Backend'e ulaşılamıyor. Lütfen main.py (FastAPI) sunucusunun çalıştığından emin olun.")

if __name__ == "__main__":
    run_simulator()
