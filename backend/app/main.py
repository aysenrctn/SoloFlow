from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from .database import engine, Base, get_db
from . import models
from . import auth
from .celery_worker import celery_app
from celery.result import AsyncResult
from pydantic import BaseModel
from typing import Optional
from .chat_service import get_investment_advice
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

class UserCreate(BaseModel):
    username: str
    password: str

class SettingsUpdate(BaseModel):
    savings_percentage: float

class TransactionRequest(BaseModel):
    description: str
    amount: float
    transaction_id: str

class ChatRequest(BaseModel):
    message: str

@app.post("/api/register")
def register(user: UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(models.User).filter(models.User.username == user.username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Username already registered")
    
    hashed_password = auth.get_password_hash(user.password)
    new_user = models.User(username=user.username, hashed_password=hashed_password)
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

@app.post("/api/chat")
def chat_with_assistant(req: ChatRequest, current_user: models.User = Depends(auth.get_current_user)):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="Gemini API key not configured")
    
    response_text = get_investment_advice(req.message, api_key)
    return {"response": response_text}

@app.get("/api/health")
def health_check():
    return {"status": "ok"}
