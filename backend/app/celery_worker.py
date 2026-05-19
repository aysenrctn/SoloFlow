from celery import Celery
import os
from .database import SessionLocal
from . import models
from . import decision_engine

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
            
        # AI Analizi için veriyi hazırla
        tx_data = decision_engine.Transaction(
            transaction_id=transaction_id,
            description=description,
            amount=amount,
            savings_percentage=user.savings_percentage
        )
        
        # AI Analizini çağır
        analysis = decision_engine.analyze_transaction(tx_data)
        
        # Kesinti miktarını AI sonucundan al (Sabit orandır)
        deduction = analysis.deduction_amount
        percentage = analysis.deduction_percentage
        
        # Kullanıcı bakiyesini güncelle
        user.total_savings = round(user.total_savings + deduction, 2)
        
        # Limit kontrolü (Threshold Logic)
        transfer_amount = 0.0
        if user.total_savings >= user.savings_threshold:
            # Kaç kere limit aşıldıysa onu hesapla (örn: 250 TL bakiye, 100 TL limit ise 200 TL aktarılır)
            multiplier = int(user.total_savings // user.savings_threshold)
            transfer_amount = multiplier * user.savings_threshold
            
            # Havuzdan düş
            user.total_savings = round(user.total_savings - transfer_amount, 2)
            
            # Yatırım makbuzunu oluştur
            new_transfer = models.InvestmentTransfer(
                user_id=user.id,
                amount=transfer_amount
            )
            db.add(new_transfer)
        
        # İşlemi veritabanına kaydet
        new_transaction = models.Transaction(
            transaction_id=transaction_id,
            user_id=user.id,
            description=description,
            amount=amount,
            deduction_amount=deduction,
            category=analysis.category,
            insight=analysis.insight,
            status="completed"
        )
        db.add(new_transaction)
        db.commit()
        
        return {
            "transaction_id": transaction_id,
            "deduction_amount": deduction,
            "deduction_percentage": percentage,
            "total_savings_so_far": user.total_savings,
            "transferred_to_investment": transfer_amount,
            "category": analysis.category,
            "insight": analysis.insight,
            "db_tx_id": new_transaction.id
        }
    finally:
        db.close()
