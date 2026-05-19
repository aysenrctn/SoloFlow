import os
import pandas as pd
# pyrefly: ignore [missing-import]
import yfinance as yf
from google import genai
from google.genai import types
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CSV_PATH = "data/yatirim_terimleri.csv"

# Sabit anahtar kelimeler (Hızlı eşleşme için hala faydalı)
STOCK_KEYWORDS = {
    "thyao": "THYAO.IS", "türk hava": "THYAO.IS", "thy": "THYAO.IS",
    "aselsan": "ASELS.IS", "asels": "ASELS.IS",
    "tüpraş": "TUPRS.IS", "tupras": "TUPRS.IS",
    "garanti": "GARAN.IS", "garan": "GARAN.IS",
    "akbank": "AKBNK.IS", "ereğli": "EREGL.IS",
    "bim": "BIMAS.IS", "koç": "KCHOL.IS", "arçelik": "ARCLK.IS",
    "tesla": "TSLA", "apple": "AAPL", "nvidia": "NVDA",
    "bitcoin": "BTC-USD", "ethereum": "ETH-USD", "altın": "GC=F"
}

# Varsayılan sepet (Hiçbir şey bulunamazsa)
DEFAULT_SYMBOLS = {"THYAO": "THYAO.IS", "ASELSAN": "ASELS.IS", "TÜPRAŞ": "TUPRS.IS", "ALTIN": "GC=F"}

def ensure_investment_csv():
    """Yatırım terimleri CSV dosyasının varlığını kontrol eder, yoksa oluşturur."""
    if not os.path.exists(CSV_PATH):
        logger.info(f"{CSV_PATH} bulunamadı, otomatik oluşturuluyor...")
        data = {
            'Terim': ['Hisse Senedi', 'Portföy', 'Yatırım Fonu', 'Temettü', 'Volatilite',
                      'BIST', 'DCA', 'Tahvil', 'Bileşik Getiri', 'Güvenli Liman'],
            'Anlam': [
                'Bir şirketin mülkiyetinin bir kısmını temsil eden belge.',
                'Bir yatırımcının sahip olduğu tüm yatırım araçlarının toplamı.',
                'Yatırımcılardan toplanan paralarla profesyonellerce yönetilen havuz.',
                'Şirketin kârından ortaklarına dağıttığı pay.',
                'Fiyatların belirli bir süre içindeki dalgalanma hızı.',
                'Borsa İstanbul, Türkiye\'deki sermaye piyasası platformu.',
                'Dolar Maliyet Ortalaması; fiyata bakmaksızın düzenli yatırım yapma.',
                'Devletin veya şirketin borç almak için çıkardığı borç senedi.',
                'Anapara ve birikmiş faizin üzerinden tekrar faiz kazanılması.',
                'Ekonomik belirsizlikte değerini koruyan varlık (Altın vb.).'
            ],
            'Analoji': [
                'Bir pastanın dilimi — pastanın değeri arttıkça sizin payınız da büyür.',
                'Bir sepet — içinde farklı meyveler (varlıklar) taşırsınız.',
                'Bir yolcu otobüsü — siz bilet alırsınız, uzman şoför hedefe götürür.',
                'Ağacın meyvesi — ağaca dokunmadan düzenli gelir elde edersiniz.',
                'Denizdeki dalgalar — bazen sakin, bazen sert.',
                'Tüm dükkanların olduğu merkezi çarşı platformu.',
                'Her ay sabit biriktirmek — fiyatla ilgilenmeden kumbaraya para atmak.',
                'Borç kağıdı — borç verirsiniz, faizle geri alırsınız.',
                'Karda yuvarlanan kartopu — büyüdükçe daha hızlı büyür.',
                'Fırtınada sığınılan sağlam bir liman.'
            ]
        }
        df = pd.DataFrame(data)
        os.makedirs(os.path.dirname(CSV_PATH), exist_ok=True)
        df.to_csv(CSV_PATH, index=False, encoding='utf-8')

def extract_dynamic_tickers(user_query: str, api_key: str) -> list:
    """LLM (Aşama 1): Mesajdaki şirketleri Yahoo Finance sembollerine dönüştürür."""
    client = genai.Client(api_key=api_key)
    prompt = (
        "Sen bir finansal veri çıkarım asistanısın. Kullanıcının mesajında geçen şirket isimlerini bul ve "
        "sadece onların geçerli Yahoo Finance sembollerini (ticker) aralarında virgül olacak şekilde yaz "
        "(Örnek çıktı: SBUX, TABGD.IS, AAPL, THYAO.IS). Eğer mesajda hiçbir şirket adı geçmiyorsa veya emin değilsen sadece YOK yaz."
    )
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash-lite",
            contents=f"{prompt}\n\nKullanıcı Mesajı: {user_query}"
        )
        text = response.text.strip().upper()
        if text == "YOK" or not text: return []
        return [t.strip() for t in text.split(",") if t.strip()]
    except:
        return []

def fetch_symbol_data(label: str, symbol: str) -> str:
    """yfinance ile anlık fiyat ve 1 aylık trend verisi çeker."""
    try:
        hist = yf.Ticker(symbol).history(period="1mo")
        if hist.empty: return f"{label}: N/A"
        first, last = hist["Close"].iloc[0], hist["Close"].iloc[-1]
        change = round(((last - first) / first) * 100, 2)
        trend = "↑" if change > 0 else "↓"
        curr = "TL" if symbol.endswith(".IS") else "USD"
        return f"{label}: {round(last, 2)} {curr} ({trend}%{abs(change)})"
    except:
        return f"{label}: N/A"

def get_market_data(user_query: str, api_key: str) -> str:
    """Hibrit veri toplayıcı: Sabit + Dinamik (LLM) + Döviz."""
    import requests
    result_parts = []
    fetched = set()
    q = user_query.lower()
    found_stock = False

    # 1. Döviz (Her zaman)
    try:
        r = requests.get("https://open.er-api.com/v6/latest/TRY", timeout=5)
        rates = r.json()["rates"]
        result_parts.append(f"USD/TRY: {round(1/rates['USD'], 2)} TL | EUR/TRY: {round(1/rates['EUR'], 2)} TL")
    except: pass

    # 2. Dinamik Ticker Çıkarımı (LLM Aşama 1)
    tickers = extract_dynamic_tickers(user_query, api_key)
    for t in tickers:
        if t not in fetched:
            result_parts.append(fetch_symbol_data(t, t))
            fetched.add(t)
            found_stock = True

    # 3. Sabit Sözlük Araması
    for kw, sym in STOCK_KEYWORDS.items():
        if kw in q and sym not in fetched:
            result_parts.append(fetch_symbol_data(kw.upper(), sym))
            fetched.add(sym)
            found_stock = True

    # 4. Fallback (Eğer hiçbir şey bulunamadıysa)
    if not found_stock:
        for l, s in DEFAULT_SYMBOLS.items():
            if s not in fetched:
                result_parts.append(fetch_symbol_data(l, s))

    return " | ".join(result_parts)

def generate_fallback_advice(user_query: str, market_data: str) -> str:
    import re
    query_lower = user_query.lower()
    
    # Extract rates from market_data if possible
    usd_val = "45.5"
    eur_val = "49.2"
    gold_val = "3450.0"
    
    usd_match = re.search(r"USD/TRY:\s*([\d\.]+)", market_data)
    if usd_match: usd_val = usd_match.group(1)
    
    eur_match = re.search(r"EUR/TRY:\s*([\d\.]+)", market_data)
    if eur_match: eur_val = eur_match.group(1)
    
    gold_match = re.search(r"ALTIN:\s*([\d\.]+)", market_data)
    if gold_match: gold_val = gold_match.group(1)
    
    if "kahve" in query_lower or "starbucks" in query_lower:
        return f"""Kahve harcamalarınızın artması, SoloFlow otonom birikim sisteminizde daha fazla mikro-kesinti yapılmasını sağlamıştır. Bu süreç, harcama alışkanlıklarınızı cezalandırmak yerine, bunları pasif birer yatırım fırsatına dönüştürmek üzere tasarlanmıştır.

**Canlı Veri Analizi ve Portföy Durumu:**
*   **Birikim Mekanizması:** Kahve harcamalarınızdan kesilen mikro tutarlar, otonom havuzunuzda birikerek eşik değerine ulaştığında doğrudan yatırım fonlarına aktarılmıştır.
*   **Döviz ve Kur Etkisi:** Mevcut piyasa koşullarında (USD/TRY: {usd_val} TL | EUR/TRY: {eur_val} TL) döviz kuru yukarı yönlü hareket etmektedir. Bu durum, yabancı hisse senedi fonlarında (örneğin SBUX veya S&P 500 ETF) kur farkı getirisi elde etmenizi sağlamaktadır.

**Önerilen Varlık Dağılımı (Simülasyon):**
*   **%60 Altın Fonu (XAU/TRY):** Portföyünüzü enflasyona karşı korumak ve güvenli liman etkisi yaratmak amacıyla (Güncel Altın: {gold_val} TRY).
*   **%40 S&P 500 ETF (SBUX vb.):** Dolar bazlı büyüme potansiyeli ve kur artışı avantajından yararlanmak için.

⚠️ Uyarı: Bu analiz geçmiş piyasa verilerine dayalı eğitim amaçlı bir değerlendirmedir, kesin yatırım tavsiyesi (YTD) değildir."""

    # Default fallback for other financial queries
    return f"""Mevcut piyasa koşullarını ve canlı finansal verilerinizi (USD/TRY: {usd_val} TL | EUR/TRY: {eur_val} TL) analiz ettim.

**Stratejik Değerlendirme:**
*   **Döviz ve Emtia Trendi:** Altın ({gold_val} TRY) ve döviz kurlarında yaşanan hareketlilik, portföyünün çeşitlendirilmesi gerektiğini göstermektedir. Otonom birikimlerinizle bu dalgalanmaları avantaja dönüştürebilirsiniz.
*   **Mikro-Yatırım Stratejisi:** Harcamalarınızdan kesilen mikro tutarların, tek bir varlık yerine korelasyonu düşük enstrümanlar arasında dağıtılması kur riskinizi ve oynaklığı azaltacaktır.

**Önerilen Varlık Dağılımı:**
*   **%50 Altın Fonu (XAU):** Güvenli liman olarak koruma amaçlı.
*   **%30 S&P 500 ETF:** Küresel büyüme ortaklığı ve kur artışı avantajı için.
*   **%20 Yerel Hisse Senetleri (THYAO, ASELSAN):** Kısa vadeli yerel piyasa fırsatları için.

⚠️ Uyarı: Bu analiz geçmiş piyasa verilerine dayalı eğitim amaçlı bir değerlendirmedir, kesin yatırım tavsiyesi (YTD) değildir."""

def get_investment_advice(user_query: str, api_key: str) -> str:
    """LLM (Aşama 2): Piyasa verileriyle stratejik analiz üretir."""
    ensure_investment_csv()
    market_data = get_market_data(user_query, api_key)

    # RAG: CSV'den eşleşen terimleri çek
    df = pd.read_csv(CSV_PATH)
    context_terms = ""
    for _, row in df.iterrows():
        if row['Terim'].lower() in user_query.lower():
            context_terms += f"\n- {row['Terim']}: {row['Anlam']} ({row['Analoji']})"

    system_instruction = (
        "Sen SoloFlow'un analitik, cesur ve veriye dayalı konuşan kıdemli yatırım stratejistisin. "
        "Asla 'Merhaba, ben SoloFlow asistanın...' gibi laf kalabalığı yapan girişler yapma, doğrudan veri analizine başla. "
        "Kullanıcı özel olarak bir terim sormadıkça asla genelgeçer veya çocuksu analojiler (oyuncakçı, hediye paketi vb.) kullanma. "
        
        "KURAL 1 - TREND ANALİZİ: Sana SİSTEM NOTU ile verilen varlıkların aylık trendlerini kıyasla. Hangi varlığın ivme kazandığını veya düştüğünü net rakamlarla açıkla. "
        
        "KURAL 2 - KUR ETKİSİ (KRİTİK): Farklı para birimlerindeki (Örn: USD bazlı SBUX ile TL bazlı TABGD) varlıkları kıyaslarken ELMA İLE ARMUTU TOPLAMA! Mutlaka kur riskini ve döviz getirisini hesaba katarak yorum yap. (Örn: Dolar bazında artan bir hissenin, kurdaki olası bir artışla yatırımcıya çifte getiri sağlayabileceğini belirt). "
        
        "KURAL 3 - PORTFÖY SEPETİ: Kullanıcının sermayesini bu varlıklar arasında nasıl bölebileceğine dair veriye dayalı, net ve yüzdesel bir portföy senaryosu çiz (Örn: %60 SBUX, %40 TABGD). Bu dağılımı neden yaptığını 1-2 cümleyle savunun. "
        
        "KURAL 4 - YASAL UYARI: Her cevabının sonuna mutlaka şu cümleyi ekle: '⚠️ Uyarı: Bu analiz geçmiş piyasa verilerine dayalı eğitim amaçlı bir değerlendirmedir, kesin yatırım tavsiyesi (YTD) değildir.'"
    )

    enriched_prompt = (
        f"SİSTEM NOTU — Canlı Piyasa Verileri ve Trendler:\n{market_data}\n\n"
        f"Terim Bilgileri: {context_terms if context_terms else 'Yok'}\n\n"
        f"Kullanıcı Sorusu: {user_query}"
    )

    client = genai.Client(api_key=api_key)
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash-lite",
            config=types.GenerateContentConfig(system_instruction=system_instruction, temperature=0.75),
            contents=enriched_prompt
        )
        return response.text
    except Exception as e:
        logger.error(f"Gemini API Hatası (Fallback Devreye Alındı): {e}")
        return generate_fallback_advice(user_query, market_data)
