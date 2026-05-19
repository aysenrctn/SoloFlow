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

def get_rule_based_analysis(description: str, savings_percentage: float) -> Optional[tuple[str, str]]:
    desc = description.lower()
    
    rules = [
        ("market", "Market", "Mutfak alışverişinden kesilen mikro tutarlar damlaya damlaya göl olur."),
        ("bakkal", "Market", "Günlük mutfak alışverişinizden yapılan kesinti otonom birikime eklendi."),
        ("gıda", "Market", "Gıda harcamanızdan küçük bir birikim kesintisi yapıldı."),
        
        ("starbucks", "Eğlence", "Kahve keyfi yaparken geleceğinize de yatırım yaptınız."),
        ("kahve", "Eğlence", "Kahve ve atıştırmalık harcamanızdan otonom birikim havuzuna katkı sağlandı."),
        ("netflix", "Eğlence", "Abonelik ödemeleriniz otonom olarak yatırıma katkı sağlıyor."),
        ("spotify", "Eğlence", "Müzik dinlerken birikiminizi artırmaya devam edin."),
        ("tiyatro", "Eğlence", "Kültür ve sanat harcamanızdan küçük bir birikim kesintisi yapıldı."),
        ("sinema", "Eğlence", "Sinema keyfi yaparken geleceğinize de küçük bir yatırım yapıldı."),
        ("oyun", "Eğlence", "Oyun harcamanızdan yapılan küçük bir kesinti portföyünüze eklendi."),
        ("salon", "Eğlence", "Eğlence harcamalarınızdan küçük bir birikim kesintisi yapıldı."),
        
        ("eğitim", "Eğitim", "Kendinize yatırım yaparken otonom olarak finansal geleceğinize de yatırım yaptınız."),
        ("dergi", "Eğitim", "Dergi ve yayın harcamanızdan küçük bir tasarruf kesintisi uygulandı."),
        ("kitap", "Eğitim", "Kitap alışverişinizden yapılan kesinti otonom birikim havuzuna aktarıldı."),
        
        ("faturası", "Fatura", "Aylık faturalarınızdan yapılan kesintilerle otonom biriktirin."),
        ("fatura", "Fatura", "Faturalarınız artık yük değil; her fatura otonom bir birikim fırsatı."),
        ("elektrik", "Fatura", "Elektrik faturası ödemenizden otonom kavanozunuza katkı sağlandı."),
        ("internet", "Fatura", "İnternet faturası ödemenizden küçük bir birikim kesintisi yapıldı."),
        ("aidat", "Fatura", "Zorunlu ödemelerinizden de tasarruf etmeyi unutmuyorsunuz."),
        ("ödemesi", "Fatura", "Aylık ödemeleriniz otonom birikimlerinizi beslemeye devam ediyor."),
        ("kira", "Fatura", "Kira ve sabit harcamalarınızdan otonom birikim yapıldı."),
        
        ("giyim", "Lüks", "Moda ve giyim harcamanızdan küçük bir dilim geleceğinize ayrıldı."),
        ("boutique", "Lüks", "Giyim alışverişinizden otonom birikim kavanozunuza katkı."),
        ("h&m", "Lüks", "Giyim alışverişinizden yapılan küçük kesinti portföyünüze eklendi."),
        ("ayakkabı", "Lüks", "Ayakkabı alışverişinizden otonom birikim kavanozunuza katkı."),
        ("mağazası", "Lüks", "Alışveriş harcamalarınızdan yapılan kesinti otonom olarak biriktirildi."),
        ("teknosa", "Lüks", "Elektronik alışverişinizi yaparken otonom tasarruf havuzunuzu beslediniz."),
        ("koçtaş", "Lüks", "Ev alışverişinizden tasarruf kavanozunuza otonom katkı."),
        
        ("restoran", "Yemek", "Dışarıda yemek keyfini birikim fırsatına dönüştürdünüz."),
        ("yemek", "Yemek", "Yemek siparişinden küçük bir tasarruf daha, afiyet olsun."),
        ("getir", "Yemek", "Yemek siparişinden küçük bir tasarruf daha, afiyet olsun."),
        
        ("muayene", "Sağlık", "Sağlık harcamalarınızdan da geleceğe küçük birikimler."),
        ("hekim", "Sağlık", "Sağlık ve doktor harcamalarınızdan otonom birikim yapıldı."),
        ("doktor", "Sağlık", "Sağlık harcamalarınızdan da geleceğe küçük birikimler."),
        ("diş", "Sağlık", "Diş hekimi harcamasından yapılan küçük kesinti portföyünüze eklendi."),
        
        ("akaryakıt", "Ulaşım", "Ulaşım giderleriniz otonom birikim havuzuna katkıda bulundu."),
        ("taksi", "Ulaşım", "Yolculuk masrafları yatırıma dönüşüyor, hedefinize yaklaşıyorsunuz."),
        ("otopark", "Ulaşım", "Yolculuk masrafları yatırıma dönüşüyor, hedefinize yaklaşıyorsunuz."),
        ("yol", "Ulaşım", "Ulaşım masraflarınız otonom birikim kavanozunuza eklendi."),
        ("ulaşım", "Ulaşım", "Yolculuk masrafları yatırıma dönüşüyor, hedefinize yaklaşıyorsunuz."),
        ("shell", "Ulaşım", "Yolculuk masrafları yatırıma dönüşüyor, hedefinize yaklaşıyorsunuz."),
        
        ("eft", "EFT", "Para transferi gerçekleşti. Birikim kavanozunuza ekleme yapıldı."),
        ("havale", "EFT", "Para transferi gerçekleşti. Birikim kavanozunuza ekleme yapıldı."),
        
        ("kuaför", "Kişisel Bakım", "Kişisel bakım harcamanızdan küçük bir birikim kesintisi yapıldı."),
        ("berber", "Kişisel Bakım", "Kişisel bakım harcamanızdan küçük bir birikim kesintisi yapıldı."),
        ("güzellik", "Kişisel Bakım", "Kişisel bakım harcamanızdan otonom birikim havuzunuza katkı sağlandı.")
    ]
    
    for kw, cat, ins in rules:
        if kw in desc:
            return cat, f"{ins} (%{savings_percentage} birikim oranı uygulandı.)"
            
    return None

def analyze_transaction(transaction: Transaction) -> AnalysisResult:
    # 1. Veri Maskeleme (Güvenlik)
    masked_desc = mask_sensitive_data(transaction.description)
    
    # 2. Kural Tabanlı Hızlı Analiz (Quota Koruması için)
    rule_res = get_rule_based_analysis(transaction.description, transaction.savings_percentage)
    if rule_res:
        category, insight = rule_res
    else:
        # 3. Gemini ile Analiz (Kategori ve İçgörü)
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
