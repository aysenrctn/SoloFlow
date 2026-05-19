<p align="center">
  <h1 align="center">SoloFlow</h1>
  <p align="center"><i>Otonom Finansal Koçunuz ve Akıllı Mikro-Yatırım Platformu</i></p>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/React%20State%20Driven-20232A?style=for-the-badge&logo=react&logoColor=61DAFB" alt="React-like State">
  <img src="https://img.shields.io/badge/WebSocket-010101?style=for-the-badge&logo=socket.io&logoColor=white" alt="WebSocket">
  <img src="https://img.shields.io/badge/Google%20Gemini-8E75C2?style=for-the-badge&logo=google-gemini&logoColor=white" alt="Google Gemini">
  <img src="https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker">
  <img src="https://img.shields.io/badge/BTK%20Hackathon%202026-blue?style=for-the-badge" alt="BTK Hackathon 2026">
</p>

---

## Proje Hakkında
SoloFlow, geleneksel gelir-gider takibi yapamayan veya bütçe disiplini sağlamakta zorlanan kullanıcılar için geliştirilmiş otonom bir yapay zeka asistanı ve mikro-yatırım platformudur. Günlük harcamalarınızdan akıllı analizlerle mikro kesintiler yaparak bunları sizin adınıza otonom olarak yönetir ve finansal farkındalığı artırarak birikimlerinizi doğrudan yatırıma dönüştürür. SoloFlow ile yatırımlarınız siz harcadıkça büyür, finansal kararlarınız yapay zekanın analitik gücüyle şekillenir.

---

## Demo Videosu
[![SoloFlow Proje Sunumu](https://img.youtube.com/vi/mN8WqZmVOOc/0.jpg)](https://youtu.be/mN8WqZmVOOc)

---

## Nasıl Çalışır? (Örnek Senaryo)
1. **Harcama:** Kullanıcı dışarıda 150 TL'ye bir kahve içer.
2. **Mikro Kesinti:** SoloFlow arka planda bunu algılar ve kullanıcının belirlediği yüzdelik doğrultusunda yüzdeliğe göre harcamayı hesaplayıp 'Kavanoz'a atar.
3. **Anlık Yansıma:** WebSocket ile portföy anında büyür ve kullanıcıya motivasyon sağlar.
4. **Otonom Yatırım:** Kavanoz kullanıcının belirlediği hedefe (Örn: 100 TL veya değiştirilen eşik değerine) ulaştığı an, para yatırım hesabına aktarılır.

---

## Temel Özellikler

*   **Gerçek Zamanlı Veri Akışı (WebSocket):** Sayfa yenileme ihtiyacını tamamen ortadan kaldıran WebSocket veri hattı sayesinde simüle edilen harcamalar, kesintiler ve cüzdandaki birikim artışları arayüze anlık olarak yansıtılır. Count-up animasyonları ile portföy gelişimini canlı izleyebilirsiniz.
*   **Akıllı 'Kavanoz' Mimarisi:** İşlem komisyonlarını ve işlem başına maliyetleri sıfırlamak amacıyla harcamalardan kesilen mikro tutarlar (4-8 lira) önce güvenli bir havuzda biriktirilir. Havuz bakiyesi, kullanıcının belirlediği eşik değerine (varsayılan 100 TL) ulaştığı anda otonom olarak tek kalemde gerçek bir yatırım emrine (Hisse/Altın/Kripto) dönüştürülür.
*   **Özgün Agentic (Ajan) Mimarisi:** Hazır, hantal ve yavaş çalışan LLM framework'leri yerine sıfırdan tasarladığımız **Two-Step LLM** karar mekanizması devrededir. Sistem, `yfinance` aracılığıyla canlı piyasa verilerini ve anlık döviz kurlarını analiz ederek kur riski ve enflasyon etkisini hesaba katan rasyonel yatırım kararları üretir.
*   **Maliyet Optimizasyonu (Smart Caching):** Gemini API üzerindeki 429 (Resource Exhausted) limit aşımlarını engellemek amacıyla **izleyici duyarlı (Connection Listener)** ve **önbellekli (Memoization Caching)** bir mekanizma kurulmuştur. Aktif kullanıcı bağlantısı yokken simülasyon askıya alınır ve aynı harcama kalıpları için tekrarlı API istekleri önbellekten karşılanır.

---

## Mimari ve Teknoloji Yığını (Tech Stack)

### Frontend
*   **HTML5, Vanilla JS & Tailwind CSS:** Hızlı sayfa yükleme süreleri, hafif DOM yapısı ve esnek, gecikmesiz animasyonlar için React gibi hantal kütüphaneler yerine saf JavaScript state yönetimi ve Tailwind CSS tercih edilmiştir.

### Backend
*   **FastAPI:** Asenkron mimarisi sayesinde yüksek performanslı REST API'ler ve anlık veri iletimi sağlayan WebSocket bağlantılarını yönetmek üzere konumlandırılmıştır.
*   **PostgreSQL & SQLAlchemy:** İlişkisel veri tutarlılığı, kullanıcı birikimleri ve yatırım makbuzlarının verimli şekilde saklanması ve sorgulanması için kullanılmıştır.

### AI & Data Layer
*   **Google Gemini 2.5 Flash:** Harcama açıklamalarından işlem kategorisi ve anlık finansal tavsiyeler üreten ana yapay zeka motorudur.
*   **yfinance:** Altın, endeksler ve hisse senetleri (SBUX, TABGD vb.) için canlı piyasa fiyatlarını çekerek ajanın doğru kararlar vermesini sağlayan veri sağlayıcıdır.

### Altyapı
*   **Docker & Docker Compose:** Tüm sistem bileşenlerinin (Postgres, Redis, Celery, Backend) izole ve taşınabilir şekilde tek bir komutla ayağa kaldırılmasını sağlar.
*   **Redis & Celery:** Uzun süren yapay zeka analizlerini ve arka plan simülasyon işlemlerini kuyruğa alarak ana API sunucusunu bloke etmeden arka planda asenkron işlemek amacıyla kullanılmıştır.

### Klasör Yapısı
```text
soloflow/
├── backend/                       # Tüm uygulama kaynak kodları
│   ├── app/                       # FastAPI Backend mantığı
│   │   ├── auth.py                # JWT ve kullanıcı yetkilendirme işlemleri
│   │   ├── celery_worker.py       # Asenkron arka plan kuyruğu (Celery)
│   │   ├── chat_service.py        # Gemini AI asistan servis entegrasyonu
│   │   ├── database.py            # PostgreSQL bağlantı ayarları
│   │   ├── decision_engine.py     # Otonom yatırım kararı veren yapay zeka motoru
│   │   ├── main.py                # FastAPI ana sunucu, websocket ve simülatör
│   │   └── models.py              # Veritabanı tabloları (SQLAlchemy)
│   ├── data/                      # Projede kullanılan veri setleri ve CSV dosyaları
│   ├── static/                    # Frontend dosyaları
│   │   └── index.html             # HTML/JS tabanlı responsive dashboard arayüzü
│   ├── Dockerfile                 # Backend'in Docker paketleme talimatları
│   └── requirements.txt           # Python kütüphane bağımlılıkları
├── .env.example                   # Jüri için çevre değişkenleri şablonu
├── .gitignore                     # Git yoksayma listesi
├── docker-compose.yml             # Çoklu konteyner orkestrasyon dosyası
└── README.md                      # Proje sunum ve dökümantasyon dosyası
```

---

## Gelecek Vizyonu
Açık Bankacılık (Open Banking) standartları (PSD2) entegrasyonu ile projenin gelecekteki aşamasında kullanıcıların gerçek kredi kartı ve hesap hareketleri anlık olarak dinlenecektir. Banka API'leri üzerinden gelen harcamalar asenkron olarak analiz edilerek, kullanıcının vadesiz mevduat hesabından otonom şekilde yatırım hesabına otomatik para aktarma (virman) talimatları tetiklenecektir.

---

## Kurulum ve Çalıştırma

Sistemi yerel makinede çalıştırmak için şu 3 basit adımı uygulamak yeterlidir:

### 1. Projeyi Klonlayın ve Klasöre Geçin
```bash
git clone https://github.com/aysenrctn/SoloFlow.git
cd soloflow
```

### 2. Çevre Değişkenlerini Yapılandırın
`backend/.env` adında bir dosya oluşturun ve içerisine geçerli Gemini API anahtarınızı tanımlayın:
```env
GEMINI_API_KEY=your_gemini_api_key_here
DATABASE_URL=postgresql://soloflow_user:soloflow_password@db:5432/soloflow_db
REDIS_URL=redis://redis:6379/0
```

### 3. Docker Compose ile Sistemi Başlatın
```bash
docker compose up -d --build
```
*Sistem ayağa kalktığında, tarayıcınızdan `http://localhost:8000` adresine giderek uygulamaya erişebilir, simüle edilen otonom birikim akışını canlı olarak izleyebilirsiniz.*
