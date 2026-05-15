from database import SessionLocal
from models import User, SavingsRule

def seed_database():
    # Veritabanı oturumunu aç
    db = SessionLocal()
    
    try:
        # Önce bu emailde bir kullanıcı var mı kontrol et (tekrar eklememek için)
        existing_user = db.query(User).filter(User.email == "test@soloflow.com").first()
        
        if not existing_user:
            print("👤 Test kullanıcısı oluşturuluyor...")
            # 1. Test Kullanıcısını Oluştur
            test_user = User(
                name="Ahmet Yılmaz",
                email="test@soloflow.com",
                savings_threshold=100.0, # 100 TL olunca yatırıma aktarılacak
                current_pool_balance=0.0
            )
            db.add(test_user)
            db.commit() # Veritabanına kaydet ve ID'sini al
            db.refresh(test_user)
            
            print(f"✅ Kullanıcı oluşturuldu! Kullanıcı ID: {test_user.id}")
            
            # 2. Bu Kullanıcı İçin Birikim Kuralları Oluştur
            print("📝 Birikim kuralları ekleniyor...")
            
            rule1 = SavingsRule(user_id=test_user.id, category="Kahve", percentage=10.0) # Kahveden %10 kesinti
            rule2 = SavingsRule(user_id=test_user.id, category="Market", percentage=5.0) # Marketten %5 kesinti
            
            db.add_all([rule1, rule2])
            db.commit()
            
            print("✅ Kurallar başarıyla eklendi!")
            print("-" * 40)
            print("LÜTFEN BU ID'Yİ ARKADAŞINIZA VERİN:")
            print(f"User ID: {test_user.id}")
            print("-" * 40)
        else:
            print("⚠️ Test kullanıcısı zaten veritabanında mevcut.")
            print(f"User ID: {existing_user.id}")
            
    except Exception as e:
        print(f"❌ Hata oluştu: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    seed_database()
