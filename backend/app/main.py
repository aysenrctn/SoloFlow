from fastapi import FastAPI, Depends, HTTPException, status, WebSocket, WebSocketDisconnect
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import func
from .database import engine, Base, get_db
from . import models
from . import auth
from . import decision_engine
from .celery_worker import celery_app
from celery.result import AsyncResult
from pydantic import BaseModel
from typing import Optional, List
from .chat_service import get_investment_advice
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import datetime
import httpx
import os
import asyncio
import random
import json
import logging

logger = logging.getLogger("soloflow")

# ──────────────────────────────────────────────
# 1. WebSocket Bağlantı Yöneticisi
# ──────────────────────────────────────────────
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket bağlandı. Aktif bağlantı: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        logger.info(f"WebSocket ayrıldı. Aktif bağlantı: {len(self.active_connections)}")

    async def broadcast(self, message: dict):
        """Bağlı tüm frontend client'larına JSON mesaj gönderir."""
        if not self.active_connections:
            return
        payload = json.dumps(message, ensure_ascii=False)
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_text(payload)
            except Exception:
                disconnected.append(connection)
        for conn in disconnected:
            self.disconnect(conn)

manager = ConnectionManager()

# ──────────────────────────────────────────────
# 2. Arka Plan Simülasyon Görevi
# ──────────────────────────────────────────────
DATASET_FILE = "/app/data/expenses_dataset.json"
FALLBACK_EXPENSES = [
    {"description": "Starbucks Filtre Kahve", "amount": 120.0},
    {"description": "Netflix Aylık Üyelik", "amount": 250.0},
    {"description": "TR123456789012345678901234 IBAN no'lu hesaba EFT", "amount": 1500.0},
    {"description": "Amazon Prime - 1234 5678 9012 3456 no'lu kart", "amount": 39.0},
    {"description": "Migros Market Alışverişi", "amount": 480.0},
    {"description": "Akaryakıt - Shell İstasyonu", "amount": 900.0},
    {"description": "Spotify Premium Üyelik", "amount": 79.0},
    {"description": "Vakıfbank Kredi Kartı Ödemesi", "amount": 3200.0},
    {"description": "Getir Yemek Siparişi", "amount": 185.0},
    {"description": "Türk Telekom Faturası", "amount": 320.0},
]

SIM_USERNAME = "sim_user"
SIM_PASSWORD = "sim_password_secret_123"


def _get_or_create_sim_user(db) -> models.User:
    """Simülatör kullanıcısını DB'de oluşturur ya da mevcut olanı döndürür.
    username, tc_no, phone veya email'e göre mevcut kaydı bulur — unique constraint hatası olmaz.
    """
    # Önce username ile bul
    user = db.query(models.User).filter(models.User.username == SIM_USERNAME).first()
    if user:
        return user
    # tc_no ile bul (önceki başarısız kayıt deneme kalıntısı olabilir)
    user = db.query(models.User).filter(models.User.tc_no == "12345678901").first()
    if user:
        logger.info(f"[Simülatör] Mevcut kullanıcı tc_no ile bulundu. (id={user.id})")
        return user
    # phone ile bul
    user = db.query(models.User).filter(models.User.phone_number == "05001234567").first()
    if user:
        logger.info(f"[Simülatör] Mevcut kullanıcı phone ile bulundu. (id={user.id})")
        return user
    # email ile bul
    user = db.query(models.User).filter(models.User.email == "simulator@soloflow.internal").first()
    if user:
        logger.info(f"[Simülatör] Mevcut kullanıcı email ile bulundu. (id={user.id})")
        return user

    # Hiç bulunamadıysa yeni oluştur
    hashed = auth.get_password_hash(SIM_PASSWORD)
    user = models.User(
        username=SIM_USERNAME,
        hashed_password=hashed,
        first_name="Sim",
        last_name="Ulator",
        tc_no="12345678901",
        birth_date="1990-01-01",
        phone_number="05001234567",
        email="simulator@soloflow.internal",
        target_investment_iban="TR000000000000000000000000",
        kvkk_approved=True,
        savings_percentage=1.0,
        total_savings=0.0,
        savings_threshold=100.0,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info(f"[Simülatör] Simülatör kullanıcısı oluşturuldu. (id={user.id})")
    return user


async def run_background_simulation():
    """
    Sunucu ayağa kalktığında arka planda sürekli çalışır.
    Her 5-10 saniyede rastgele bir harcama üretir, doğrudan DB ve
    decision_engine üzerinden işler, WebSocket ile tüm client'lara yayınlar.
    HTTP isteği atmaz — Docker localhost sorunu yoktur.
    """
    await asyncio.sleep(4)  # Uvicorn + DB tamamen hazır olana kadar bekle
    logger.info("[Simülatör] Arka plan simülasyonu başlatılıyor...")

    # Veri setini yükle
    expenses = FALLBACK_EXPENSES
    if os.path.exists(DATASET_FILE):
        try:
            with open(DATASET_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if loaded:
                    expenses = loaded
                    logger.info(f"[Simülatör] {len(expenses)} adet harcama verisi yüklendi.")
        except Exception as e:
            logger.warning(f"[Simülatör] Veri seti okunamadı, fallback kullanılıyor: {e}")

    # Simülatör kullanıcısını DB'de hazırla
    from .database import SessionLocal
    try:
        db = SessionLocal()
        sim_user = _get_or_create_sim_user(db)
        db.close()
    except Exception as e:
        logger.error(f"[Simülatör] Kullanıcı oluşturulamadı: {e}")
        return

    logger.info("[Simülatör] Döngü başladı. Her 5-10 saniyede harcama üretilecek.")

    while True:
        if not manager.active_connections:
            logger.info("[Simülatör] Aktif WebSocket bağlantısı yok. Simülasyon uyutuluyor...")
            await asyncio.sleep(5)
            continue

        sleep_time = random.randint(5, 10)
        await asyncio.sleep(sleep_time)

        expense = random.choice(expenses).copy()
        amount = round(expense["amount"] * random.uniform(0.85, 1.2), 2)
        tx_id = f"SIM-{random.randint(1000, 9999)}"

        logger.info(f"[Simülatör] Yeni harcama: {expense['description']} — {amount} TL")

        # Senkron DB işlemini thread pool'da çalıştır (asyncio'yu bloke etme)
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            _process_sim_transaction,
            sim_user.id,
            amount,
            expense["description"],
            tx_id,
        )

        if result:
            broadcast_payload = {
                "event": "new_transaction",
                "transaction_id": tx_id,
                "description": expense["description"],
                "amount": amount,
                "category": result.get("category", "Bilinmiyor"),
                "insight": result.get("insight", ""),
                "deduction_amount": result.get("deduction_amount", 0),
                "deduction_percentage": result.get("deduction_percentage", 0),
                "total_savings_so_far": result.get("total_savings_so_far", 0),
                "transferred_to_investment": result.get("transferred_to_investment", 0),
                "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
            }
            await manager.broadcast(broadcast_payload)
            logger.info(
                f"[Simülatör] Yayınlandı → Kesinti: {result.get('deduction_amount')} TL "
                f"| Toplam Birikim: {result.get('total_savings_so_far')} TL"
            )


def _process_sim_transaction(user_id: int, amount: float, description: str, transaction_id: str):
    """
    Senkron: DB'den kullanıcıyı çeker, decision_engine ile analiz eder,
    birikim hesaplar ve kaydeder. HTTP isteği atmaz — thread pool'da çalışır.
    """
    from .database import SessionLocal
    db = SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.id == user_id).first()
        if not user:
            logger.error(f"[Simülatör] Kullanıcı bulunamadı: id={user_id}")
            return None

        # Decision engine ile analiz (Gemini API çağrısı buradan yapılır)
        tx_data = decision_engine.Transaction(
            transaction_id=transaction_id,
            description=description,
            amount=amount,
            savings_percentage=user.savings_percentage,
        )
        analysis = decision_engine.analyze_transaction(tx_data)

        deduction = analysis.deduction_amount
        percentage = analysis.deduction_percentage

        # Birikim havuzunu güncelle
        user.total_savings = round(user.total_savings + deduction, 2)

        # Eşik aşıldıysa yatırım transferi
        transfer_amount = 0.0
        if user.total_savings >= user.savings_threshold:
            multiplier = int(user.total_savings // user.savings_threshold)
            transfer_amount = multiplier * user.savings_threshold
            user.total_savings = round(user.total_savings - transfer_amount, 2)
            new_transfer = models.InvestmentTransfer(user_id=user.id, amount=transfer_amount)
            db.add(new_transfer)
            logger.info(f"[Simülatör] 🚀 {transfer_amount} TL yatırım fonuna aktarıldı!")

        # İşlemi kaydet
        new_tx = models.Transaction(
            transaction_id=transaction_id,
            user_id=user.id,
            description=description,
            amount=amount,
            deduction_amount=deduction,
            category=analysis.category,
            insight=analysis.insight,
            status="completed",
        )
        db.add(new_tx)
        db.commit()

        return {
            "transaction_id": transaction_id,
            "deduction_amount": deduction,
            "deduction_percentage": percentage,
            "total_savings_so_far": user.total_savings,
            "transferred_to_investment": transfer_amount,
            "category": analysis.category,
            "insight": analysis.insight,
        }
    except Exception as e:
        logger.error(f"[Simülatör] İşlem hatası: {e}")
        db.rollback()
        return None
    finally:
        db.close()


# ──────────────────────────────────────────────
# 3. Lifespan (startup/shutdown) — Arka plan görevi buradan başlar
# ──────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Tabloları oluştur
    Base.metadata.create_all(bind=engine)
    # Simülatörü arka planda başlat
    sim_task = asyncio.create_task(run_background_simulation())
    logger.info("[Lifespan] Uygulama başladı, simülatör görevi oluşturuldu.")
    yield
    # Shutdown: görevi temizle
    sim_task.cancel()
    try:
        await sim_task
    except asyncio.CancelledError:
        pass
    logger.info("[Lifespan] Uygulama kapatıldı.")


app = FastAPI(title="SoloFlow API", lifespan=lifespan)

# CORS ayarları
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Statik dosyalar
app.mount("/static", StaticFiles(directory="static"), name="static")


# ──────────────────────────────────────────────
# 4. WebSocket Endpoint
# ──────────────────────────────────────────────
@app.websocket("/ws/transactions")
async def websocket_transactions(websocket: WebSocket):
    """
    Frontend bu endpoint'e bağlanarak anlık işlem verilerini alır.
    Yeni bir harcama işlendiğinde otomatik olarak JSON verisi push edilir.
    """
    await manager.connect(websocket)
    try:
        while True:
            # Bağlantıyı açık tutmak için ping bekle (client kapanırsa exception fırlar)
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)


# ──────────────────────────────────────────────
# 5. HTTP Endpoint'ler (değişmedi)
# ──────────────────────────────────────────────

@app.get("/")
def read_root():
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/static/index.html")


class UserCreate(BaseModel):
    username: str
    password: str
    first_name: str
    last_name: str
    tc_no: str
    birth_date: str
    phone_number: str
    email: str
    target_investment_iban: str
    kvkk_approved: bool


class SettingsUpdate(BaseModel):
    savings_percentage: float
    savings_threshold: Optional[float] = None


class TransactionRequest(BaseModel):
    description: str
    amount: float
    transaction_id: str


class ChatRequest(BaseModel):
    message: str


class ProfileUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone_number: Optional[str] = None
    email: Optional[str] = None
    target_investment_iban: Optional[str] = None


@app.post("/api/register", summary="Yeni Kullanıcı Kayıt", tags=["Kimlik Doğrulama"])
def register(user: UserCreate, db: Session = Depends(get_db)):
    if not user.kvkk_approved:
        raise HTTPException(status_code=400, detail="KVKK onayı zorunludur.")
    if len(user.tc_no) != 11 or not user.tc_no.isdigit():
        raise HTTPException(status_code=400, detail="Geçersiz T.C. Kimlik Numarası.")
    if not user.target_investment_iban.startswith("TR") or len(user.target_investment_iban) != 26:
        raise HTTPException(status_code=400, detail="Geçersiz IBAN formatı. TR ile başlayan 26 haneli IBAN giriniz.")
    if db.query(models.User).filter(models.User.username == user.username).first():
        raise HTTPException(status_code=400, detail="Bu kullanıcı adı zaten kayıtlı.")
    if db.query(models.User).filter(models.User.tc_no == user.tc_no).first():
        raise HTTPException(status_code=400, detail="Bu T.C. Kimlik Numarası zaten kayıtlı.")
    if db.query(models.User).filter(models.User.email == user.email).first():
        raise HTTPException(status_code=400, detail="Bu e-posta adresi zaten kayıtlı.")
    if db.query(models.User).filter(models.User.phone_number == user.phone_number).first():
        raise HTTPException(status_code=400, detail="Bu telefon numarası zaten kayıtlı.")

    hashed_password = auth.get_password_hash(user.password)
    new_user = models.User(
        username=user.username,
        hashed_password=hashed_password,
        first_name=user.first_name,
        last_name=user.last_name,
        tc_no=user.tc_no,
        birth_date=user.birth_date,
        phone_number=user.phone_number,
        email=user.email,
        target_investment_iban=user.target_investment_iban,
        kvkk_approved=user.kvkk_approved,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return {"message": "Kayıt başarılı", "user_id": new_user.id}


@app.post("/api/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == form_data.username).first()
    if not user or not auth.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Hatalı kullanıcı adı veya şifre",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = auth.create_access_token(data={"sub": user.username})
    return {"access_token": access_token, "token_type": "bearer"}


@app.put("/api/settings")
def update_settings(
    settings: SettingsUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    if settings.savings_percentage < 0 or settings.savings_percentage > 100:
        raise HTTPException(status_code=400, detail="Geçersiz yüzde")
    current_user.savings_percentage = settings.savings_percentage
    
    if settings.savings_threshold is not None:
        if settings.savings_threshold <= 0:
            raise HTTPException(status_code=400, detail="Geçersiz aktarım eşiği")
        current_user.savings_threshold = settings.savings_threshold
        
    db.commit()
    return {
        "message": "Ayarlar güncellendi",
        "new_percentage": current_user.savings_percentage,
        "new_threshold": current_user.savings_threshold,
    }


@app.get("/api/savings", summary="Birikim Durumu", tags=["Birikim"])
def get_savings(current_user: models.User = Depends(auth.get_current_user)):
    percentage_filled = 0.0
    if current_user.savings_threshold > 0:
        percentage_filled = round((current_user.total_savings / current_user.savings_threshold) * 100, 1)
    return {
        "total_savings": current_user.total_savings,
        "savings_threshold": current_user.savings_threshold,
        "savings_percentage_rate": current_user.savings_percentage,
        "pool_fill_percentage": min(percentage_filled, 100.0),
    }


@app.post("/api/transactions")
def process_transaction(
    req: TransactionRequest,
    current_user: models.User = Depends(auth.get_current_user),
):
    task = celery_app.send_task(
        "process_transaction_task",
        args=[current_user.id, req.amount, req.description, req.transaction_id],
    )
    return {"message": "İşlem sıraya alındı", "task_id": task.id}


@app.get("/api/transactions/status/{task_id}")
def get_task_status(task_id: str):
    task_result = AsyncResult(task_id, app=celery_app)
    if task_result.state == "PENDING":
        return {"status": "İşleniyor..."}
    elif task_result.state != "FAILURE":
        return {"status": "Tamamlandı", "result": task_result.result}
    else:
        return {"status": "Hata", "result": str(task_result.info)}


@app.get("/api/transactions")
def get_transactions(
    skip: int = 0,
    limit: int = 10,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    transactions = (
        db.query(models.Transaction)
        .filter(models.Transaction.user_id == current_user.id)
        .order_by(models.Transaction.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return {"transactions": transactions}


@app.post("/api/chat", summary="Yatırım Danışmanı Chatbot", tags=["Chatbot"])
def chat_with_assistant(
    req: ChatRequest,
    current_user: models.User = Depends(auth.get_current_user),
):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="Gemini API anahtarı yapılandırılmamış.")
    response_text = get_investment_advice(req.message, api_key)
    return {"response": response_text}


@app.get("/api/health")
def health_check():
    return {"status": "ok", "websocket_connections": len(manager.active_connections)}


@app.get("/api/transfers", summary="Yatırım Makbuzları", tags=["Yatırım"])
def get_transfers(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    transfers = (
        db.query(models.InvestmentTransfer)
        .filter(models.InvestmentTransfer.user_id == current_user.id)
        .order_by(models.InvestmentTransfer.timestamp.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    total_invested = (
        db.query(func.sum(models.InvestmentTransfer.amount))
        .filter(models.InvestmentTransfer.user_id == current_user.id)
        .scalar()
        or 0.0
    )
    return {
        "total_invested": round(total_invested, 2),
        "transfer_count": len(transfers),
        "transfers": [{"id": t.id, "amount": t.amount, "timestamp": t.timestamp} for t in transfers],
    }


@app.get("/api/summary", summary="Dashboard Özeti", tags=["Dashboard"])
def get_summary(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    now = datetime.datetime.utcnow()
    start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    monthly_spent = (
        db.query(func.sum(models.Transaction.amount))
        .filter(models.Transaction.user_id == current_user.id, models.Transaction.timestamp >= start_of_month)
        .scalar()
        or 0.0
    )
    monthly_saved = (
        db.query(func.sum(models.Transaction.deduction_amount))
        .filter(models.Transaction.user_id == current_user.id, models.Transaction.timestamp >= start_of_month)
        .scalar()
        or 0.0
    )
    monthly_invested = (
        db.query(func.sum(models.InvestmentTransfer.amount))
        .filter(models.InvestmentTransfer.user_id == current_user.id, models.InvestmentTransfer.timestamp >= start_of_month)
        .scalar()
        or 0.0
    )
    tx_count = (
        db.query(func.count(models.Transaction.id))
        .filter(models.Transaction.user_id == current_user.id, models.Transaction.timestamp >= start_of_month)
        .scalar()
        or 0
    )

    return {
        "user": {
            "full_name": f"{current_user.first_name} {current_user.last_name}",
            "username": current_user.username,
            "savings_percentage": current_user.savings_percentage,
        },
        "this_month": {
            "total_spent": round(monthly_spent, 2),
            "total_saved": round(monthly_saved, 2),
            "total_invested": round(monthly_invested, 2),
            "transaction_count": tx_count,
        },
        "pool": {
            "balance": current_user.total_savings,
            "threshold": current_user.savings_threshold,
            "fill_percentage": min(
                round((current_user.total_savings / current_user.savings_threshold) * 100, 1)
                if current_user.savings_threshold > 0
                else 0.0,
                100.0,
            ),
        },
    }


@app.get("/api/market", summary="Piyasa Verileri", tags=["Piyasa"])
async def get_market_data():
    api_key = os.getenv("COLLECTAPI_KEY")
    if not api_key:
        # 2026 yılı güncel piyasa fiyat seviyeleri simüle edilir
        usd_change = round(random.uniform(-0.05, 0.05), 4)
        eur_change = round(random.uniform(-0.05, 0.05), 4)
        xau_change = round(random.uniform(-6.00, 6.00), 2)
        xag_change = round(random.uniform(-0.10, 0.10), 2)

        usd_selling = round(45.50 + usd_change, 2)
        usd_buying = round(usd_selling - 0.12, 2)
        
        eur_selling = round(49.30 + eur_change, 2)
        eur_buying = round(eur_selling - 0.15, 2)

        xau_selling = round(3450.00 + xau_change, 2)
        xau_buying = round(xau_selling - 5.50, 2)

        xag_selling = round(45.80 + xag_change, 2)
        xag_buying = round(xag_selling - 0.15, 2)

        return {
            "source": "dynamic_mock",
            "rates": [
                {"code": "USD", "name": "Amerikan Doları", "buying": usd_buying, "selling": usd_selling, "change": round(0.35 + random.uniform(-0.02, 0.02), 2)},
                {"code": "EUR", "name": "Euro", "buying": eur_buying, "selling": eur_selling, "change": round(-0.18 + random.uniform(-0.02, 0.02), 2)},
                {"code": "XAU", "name": "Gram Altın", "buying": xau_buying, "selling": xau_selling, "change": round(1.45 + random.uniform(-0.05, 0.05), 2)},
                {"code": "XAG", "name": "Gümüş", "buying": xag_buying, "selling": xag_selling, "change": round(0.85 + random.uniform(-0.03, 0.03), 2)},
            ],
        }
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://api.collectapi.com/economy/allCurrency",
                headers={"authorization": f"apikey {api_key}", "content-type": "application/json"},
                timeout=5,
            )
            data = resp.json()
            rates = data.get("result", [])
            filtered = [r for r in rates if r.get("code") in ("USD", "EUR", "XAU", "XAG")]
            return {"source": "live", "rates": filtered}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Piyasa verisi alınamadı: {e}")


@app.get("/api/profile", summary="Kullanıcı Profil Bilgileri", tags=["Profil"])
def get_profile(current_user: models.User = Depends(auth.get_current_user)):
    return {
        "username": current_user.username,
        "first_name": current_user.first_name,
        "last_name": current_user.last_name,
        "tc_no": current_user.tc_no,
        "birth_date": current_user.birth_date,
        "phone_number": current_user.phone_number,
        "email": current_user.email,
        "target_investment_iban": current_user.target_investment_iban,
        "savings_percentage": current_user.savings_percentage,
        "savings_threshold": current_user.savings_threshold,
    }


@app.put("/api/profile", summary="Kullanıcı Profil Bilgilerini Güncelle", tags=["Profil"])
def update_profile(
    profile_data: ProfileUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    if profile_data.first_name is not None:
        current_user.first_name = profile_data.first_name
    if profile_data.last_name is not None:
        current_user.last_name = profile_data.last_name
    if profile_data.phone_number is not None:
        current_user.phone_number = profile_data.phone_number
    if profile_data.email is not None:
        current_user.email = profile_data.email
    if profile_data.target_investment_iban is not None:
        iban = profile_data.target_investment_iban.strip().replace(" ", "")
        if iban:
            if not iban.startswith("TR") or len(iban) != 26:
                raise HTTPException(status_code=400, detail="Geçersiz IBAN formatı. TR ile başlayan 26 haneli IBAN giriniz.")
            current_user.target_investment_iban = iban

    db.commit()
    db.refresh(current_user)
    return {"status": "success", "message": "Profil bilgileri güncellendi."}
