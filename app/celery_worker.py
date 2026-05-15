from celery import Celery
import os
from .database import SessionLocal
from . import models

CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")

celery_app = Celery("soloflow_tasks", broker=CELERY_BROKER_URL, backend=CELERY_RESULT_BACKEND)

@celery_app.task(name="process_transaction_task")
def process_transaction_task(user_id: int, amount: float, description: str, transaction_id: str):
    db = SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.id == user_id).first()
        if not user:
            return {"error": "Kullanıcı bulunamadı"}
            
        # Kesintiyi hesapla
        percentage = user.savings_percentage
        deduction = round(amount * (percentage / 100.0), 2)
        
        # Kullanıcı bakiyesini güncelle
        user.total_savings = round(user.total_savings + deduction, 2)
        
        # İşlemi veritabanına kaydet
        new_transaction = models.Transaction(
            transaction_id=transaction_id,
            user_id=user.id,
            description=description,
            amount=amount,
            deduction_amount=deduction,
            status="completed"
        )
        db.add(new_transaction)
        db.commit()
        
        return {
            "transaction_id": transaction_id,
            "deduction_amount": deduction,
            "deduction_percentage": percentage,
            "total_savings_so_far": user.total_savings,
            "db_tx_id": new_transaction.id
        }
    finally:
        db.close()
