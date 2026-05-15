from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from .database import engine, Base, get_db
from . import models
from . import auth
from .celery_worker import celery_app
from celery.result import AsyncResult
from pydantic import BaseModel
from typing import Optional

# Tabloları oluştur
Base.metadata.create_all(bind=engine)

app = FastAPI(title="SoloFlow API")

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

@app.get("/api/savings")
def get_savings(current_user: models.User = Depends(auth.get_current_user)):
    return {"total_savings": current_user.total_savings}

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

@app.get("/api/health")
def health_check():
    return {"status": "ok"}
