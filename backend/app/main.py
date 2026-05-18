from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import func
from .database import engine, Base, get_db
from . import models
from . import auth
from .celery_worker import celery_app
from celery.result import AsyncResult
from pydantic import BaseModel
from typing import Optional
from .chat_service import get_investment_advice
from fastapi.staticfiles import StaticFiles
import datetime
import httpx
import os

# Tabloları oluştur
Base.metadata.create_all(bind=engine)

app = FastAPI(title="SoloFlow API")

# CORS ayarları - Tarayıcıdan erişim için gerekli
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Geliştirme aşamasında her yerden erişime izin veriyoruz
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Statik dosyaları sun (Frontend)
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def read_root():
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/static/index.html")

class UserCreate(BaseModel):
    # Giriş bilgileri
    username: str
    password: str

    # KYC: Yasal Kimlik
    first_name: str
    last_name: str
    tc_no: str
    birth_date: str  # YYYY-MM-DD formatında

    # KYC: İletişim
    phone_number: str
    email: str

    # Açık Bankacılık & SoloFlow
    target_investment_iban: str
    kvkk_approved: bool

class SettingsUpdate(BaseModel):
    savings_percentage: float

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
    # KVKK onayı zorunlu
    if not user.kvkk_approved:
        raise HTTPException(status_code=400, detail="KVKK onayı zorunludur.")

    # TC No uzunluk kontrolü
    if len(user.tc_no) != 11 or not user.tc_no.isdigit():
        raise HTTPException(status_code=400, detail="Geçersiz T.C. Kimlik Numarası.")

    # IBAN format kontrolü
    if not user.target_investment_iban.startswith("TR") or len(user.target_investment_iban) != 26:
        raise HTTPException(status_code=400, detail="Geçersiz IBAN formatı. TR ile başlayan 26 haneli IBAN giriniz.")

    # Tekrarı kontrol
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
def update_settings(settings: SettingsUpdate, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    if settings.savings_percentage < 0 or settings.savings_percentage > 100:
        raise HTTPException(status_code=400, detail="Geçersiz yüzde")
    current_user.savings_percentage = settings.savings_percentage
    db.commit()
    return {"message": "Ayarlar güncellendi", "new_percentage": current_user.savings_percentage}

@app.get("/api/savings", summary="Birikim Durumu", tags=["Birikim"])
def get_savings(current_user: models.User = Depends(auth.get_current_user)):
    """Tasarruf Kavanozu sayfası için: Toplam birikim, hedef ve doluluk oranı."""
    percentage_filled = 0.0
    if current_user.savings_threshold > 0:
        percentage_filled = round((current_user.total_savings / current_user.savings_threshold) * 100, 1)
    return {
        "total_savings": current_user.total_savings,
        "savings_threshold": current_user.savings_threshold,
        "savings_percentage_rate": current_user.savings_percentage,
        "pool_fill_percentage": min(percentage_filled, 100.0),  # max 100%
    }

@app.post("/api/transactions")
def process_transaction(req: TransactionRequest, current_user: models.User = Depends(auth.get_current_user)):
    # İşlemi Celery'e gönder (Arka plan asenkron görev)
    task = celery_app.send_task(
        "process_transaction_task",
        args=[current_user.id, req.amount, req.description, req.transaction_id]
    )
    return {"message": "İşlem sıraya alındı", "task_id": task.id}

@app.get("/api/transactions/status/{task_id}")
def get_task_status(task_id: str):
    task_result = AsyncResult(task_id, app=celery_app)
    if task_result.state == 'PENDING':
        return {"status": "İşleniyor..."}
    elif task_result.state != 'FAILURE':
        return {"status": "Tamamlandı", "result": task_result.result}
    else:
        return {"status": "Hata", "result": str(task_result.info)}

@app.get("/api/transactions")
def get_transactions(skip: int = 0, limit: int = 10, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    transactions = db.query(models.Transaction).filter(models.Transaction.user_id == current_user.id).order_by(models.Transaction.id.desc()).offset(skip).limit(limit).all()
    return {"transactions": transactions}

@app.post("/api/chat", summary="Yatırım Danışmanı Chatbot", tags=["Chatbot"])
def chat_with_assistant(req: ChatRequest, current_user: models.User = Depends(auth.get_current_user)):
    """Nazlı'nın geliştirdiği AI Chatbot: Canlı piyasa verisiyle kişiselleştirilmiş yatırım analizi."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="Gemini API anahtarı yapılandırılmamış.")
    response_text = get_investment_advice(req.message, api_key)
    return {"response": response_text}

@app.get("/api/health")
def health_check():
    return {"status": "ok"}

# --- Yatırım Geçmişi ---
@app.get("/api/transfers", summary="Yatırım Makbuzları", tags=["Yatırım"])
def get_transfers(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    """Yatırım Geçmişi sayfası için: Havuzdan yatırıma aktarılan tüm kayıtlar."""
    transfers = (
        db.query(models.InvestmentTransfer)
        .filter(models.InvestmentTransfer.user_id == current_user.id)
        .order_by(models.InvestmentTransfer.timestamp.desc())
        .offset(skip).limit(limit)
        .all()
    )
    total_invested = db.query(
        func.sum(models.InvestmentTransfer.amount)
    ).filter(models.InvestmentTransfer.user_id == current_user.id).scalar() or 0.0

    return {
        "total_invested": round(total_invested, 2),
        "transfer_count": len(transfers),
        "transfers": [
            {"id": t.id, "amount": t.amount, "timestamp": t.timestamp}
            for t in transfers
        ]
    }

# --- Dashboard Özeti ---
@app.get("/api/summary", summary="Dashboard Özeti", tags=["Dashboard"])
def get_summary(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    """Dashboard ana sayfası için: Bu aya ait harcama, birikim ve yatırım toplamı."""
    now = datetime.datetime.utcnow()
    start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    monthly_spent = db.query(
        func.sum(models.Transaction.amount)
    ).filter(
        models.Transaction.user_id == current_user.id,
        models.Transaction.timestamp >= start_of_month
    ).scalar() or 0.0

    monthly_saved = db.query(
        func.sum(models.Transaction.deduction_amount)
    ).filter(
        models.Transaction.user_id == current_user.id,
        models.Transaction.timestamp >= start_of_month
    ).scalar() or 0.0

    monthly_invested = db.query(
        func.sum(models.InvestmentTransfer.amount)
    ).filter(
        models.InvestmentTransfer.user_id == current_user.id,
        models.InvestmentTransfer.timestamp >= start_of_month
    ).scalar() or 0.0

    tx_count = db.query(func.count(models.Transaction.id)).filter(
        models.Transaction.user_id == current_user.id,
        models.Transaction.timestamp >= start_of_month
    ).scalar() or 0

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
                if current_user.savings_threshold > 0 else 0.0,
                100.0
            ),
        }
    }

# --- Piyasa Verileri (Dış API) ---
@app.get("/api/market", summary="Piyasa Verileri", tags=["Piyasa"])
async def get_market_data():
    """Piyasa Özeti bölmü için: USD/TRY, EUR/TRY, Altın, Gümüş canlı kur."""
    # collectapi.com API - Ücretsiz katman ile dakika başına güncellenir
    # Gerçek entegrasyon için COLLECTAPI_KEY .env dosyasına eklenmelidir.
    import os
    api_key = os.getenv("COLLECTAPI_KEY")
    if not api_key:
        # API key yokken tarayıcıda test edilebilsin diye statik veri döndür
        return {
            "source": "static_mock",
            "rates": [
                {"code": "USD", "name": "Dolar", "buying": 32.45, "selling": 32.55, "change": 0.42},
                {"code": "EUR", "name": "Euro", "buying": 34.80, "selling": 34.92, "change": -0.12},
                {"code": "XAU", "name": "Altın", "buying": 2415.80, "selling": 2420.00, "change": 1.25},
                {"code": "XAG", "name": "Gümüş", "buying": 32.10, "selling": 32.20, "change": 0.55},
            ]
        }
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://api.collectapi.com/economy/allCurrency",
                headers={"authorization": f"apikey {api_key}", "content-type": "application/json"},
                timeout=5
            )
            data = resp.json()
            rates = data.get("result", [])
            filtered = [r for r in rates if r.get("code") in ("USD", "EUR", "XAU", "XAG")]
            return {"source": "live", "rates": filtered}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Piyasa verisi alınamadı: {e}")

# --- Profil Bilgileri ---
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
    current_user: models.User = Depends(auth.get_current_user)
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
