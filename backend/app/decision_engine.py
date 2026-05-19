from pydantic import BaseModel
from typing import Optional
import re
import os
import json
import logging
from dotenv import load_dotenv
from google import genai

load_dotenv()

# Gemini Config
api_key = os.getenv("GEMINI_API_KEY")
if api_key and api_key != "buraya_api_anahtarinizi_yazin":
    client = genai.Client(api_key=api_key)

# Caching dictionary to prevent redundant Gemini API calls
api_cache = {}

class Transaction(BaseModel):
    transaction_id: Optional[str] = None
    timestamp: Optional[str] = None
    description: str
    amount: float
    savings_percentage: float

class GeminiInsight(BaseModel):
    category: str
    insight: str

class AnalysisResult(BaseModel):
    transaction_id: Optional[str] = None
    original_description: str
    masked_description: str
    amount: float
    category: str
    deduction_percentage: float
    deduction_amount: float
    explanation: str
    insight: str
    total_savings_so_far: Optional[float] = 0.0

def mask_sensitive_data(text: str) -> str:
    # IBAN Maskeleme (TR ile başlayan 26 hane)
    text = re.sub(r'TR\d{24}', 'TR** **** **** **** **** ****', text)
    
    # Kart Numarası Maskeleme (16 hane)
    text = re.sub(r'\d{4} \d{4} \d{4} \d{4}', '**** **** **** ****', text)
    
    return text

def analyze_transaction(transaction: Transaction) -> AnalysisResult:
    # 1. Veri Maskeleme (Güvenlik)
    masked_desc = mask_sensitive_data(transaction.description)
    
    # 2. Gemini ile Analiz (Kategori ve İçgörü)
    category = "Bilinmiyor"
    insight = "Gemini API bağlantısı kurulamadı veya anahtar eksik."
    
    cache_key = transaction.description
    if cache_key in api_cache:
        category, insight = api_cache[cache_key]
        logging.info(f"[Cache Hit] '{cache_key}' için önbellekteki veri kullanıldı.")
    elif api_key and api_key != "buraya_api_anahtarinizi_yazin":
        try:
            prompt = f"""
            Rol: Sen profesyonel bir Finansal Analist ve AI Agent'sın.
            Görev: Sana gelen banka harcama açıklamasını analiz et. Bu harcamanın kategorisini (Market, Lüks, Eğlence, Fatura, Ulaşım vb.) belirle.
            Kural: Sadece JSON formatında 'category' ve 'insight' alanlarını döndür. Insight alanında, '{transaction.savings_percentage}%' olan mevcut birikim hedefini göz önünde bulundurarak kullanıcıya kısa bir motivasyon/uyarı mesajı ver. 
            Harcama Açıklaması: {masked_desc}
            Tutar: {transaction.amount}
            """
            
            # response_schema desteği güncel paketlerde var
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
                config=genai.types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=GeminiInsight
                )
            )
            data = json.loads(response.text)
            category = data.get("category", "Bilinmiyor")
            insight = data.get("insight", "İçgörü oluşturulamadı.")
            
            # Save to cache
            api_cache[cache_key] = (category, insight)
        except Exception as e:
            logging.error(f"Gemini API Hatası: {e}")
            insight = f"Analiz sırasında hata oluştu: {e}"

    # 3. Kesinti Oranını ve Tutarını Hesaplama (Sabit, kullanıcı tercihi neyse o)
    percentage = transaction.savings_percentage
    deduction = round(transaction.amount * (percentage / 100.0), 2)
    
    explanation = f"Kullanıcı tercihi doğrultusunda %{percentage} oranında birikim kesintisi uygulandı."
    
    return AnalysisResult(
        transaction_id=transaction.transaction_id,
        original_description=transaction.description,
        masked_description=masked_desc,
        amount=transaction.amount,
        category=category,
        deduction_percentage=percentage,
        deduction_amount=deduction,
        explanation=explanation,
        insight=insight
    )
