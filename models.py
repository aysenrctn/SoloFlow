from sqlalchemy import Column, Integer, String, Float, Boolean, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid
from database import Base

# Rastgele ve eşsiz ID (UUID) üreten yardımcı fonksiyon
def generate_uuid():
    return str(uuid.uuid4())

class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=generate_uuid)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    savings_threshold = Column(Float, default=100.0) # Havuzun boşalma limiti
    current_pool_balance = Column(Float, default=0.0) # Havuzdaki güncel bakiye
    
    # İlişkiler (Bir kullanıcının birden fazla kuralı, işlemi vb. olabilir)
    rules = relationship("SavingsRule", back_populates="owner")
    transactions = relationship("Transaction", back_populates="owner")
    transfers = relationship("InvestmentTransfer", back_populates="owner")

class SavingsRule(Base):
    __tablename__ = "savings_rules"

    id = Column(String, primary_key=True, default=generate_uuid)
    user_id = Column(String, ForeignKey("users.id"))
    category = Column(String, nullable=False) # Örn: "Kahve", "Market"
    percentage = Column(Float, nullable=False) # Örn: 10.0 (%10 kesinti)

    owner = relationship("User", back_populates="rules")

class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(String, primary_key=True, default=generate_uuid)
    user_id = Column(String, ForeignKey("users.id"))
    amount = Column(Float, nullable=False) # Örn: 150.0 TL
    merchant = Column(String, nullable=False) # Örn: "Starbucks"
    category = Column(String, nullable=False) # Örn: "Kahve"
    created_at = Column(DateTime, default=datetime.utcnow)
    ai_processed = Column(Boolean, default=False) # Yapay zeka işledi mi?

    owner = relationship("User", back_populates="transactions")

class InvestmentTransfer(Base):
    __tablename__ = "investment_transfers"

    id = Column(String, primary_key=True, default=generate_uuid)
    user_id = Column(String, ForeignKey("users.id"))
    amount = Column(Float, nullable=False) # Aktarılan Tutar
    transferred_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="transfers")
