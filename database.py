import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

# .env dosyasındaki değişkenleri yükle
load_dotenv()

# Veritabanı bağlantı linkini al (varsayılan olarak docker içindeki postgres)
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL")

# SQLAlchemy motorunu oluştur
engine = create_engine(SQLALCHEMY_DATABASE_URL)

# Veritabanı oturumlarını (session) yönetecek sınıfı oluştur
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Tüm tabloların miras alacağı temel sınıf
Base = declarative_base()

# API isteklerinde veritabanı bağlantısını açıp kapatacak yardımcı fonksiyon
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
