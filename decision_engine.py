from pydantic import BaseModel
from typing import Optional

class Transaction(BaseModel):
    description: str
    amount: float

class AnalysisResult(BaseModel):
    original_description: str
    amount: float
    category: str
    deduction_percentage: float
    deduction_amount: float
    explanation: str

# Dinamik Kurallar (Hangi kategoriye yüzde kaç kesinti uygulanacak)
RULES = {
    "Kahve": 10.0,
    "Eğlence": 5.0,
    "Market": 2.0,
    "Fatura": 0.0,
    "Oyun": 15.0,
    "Diğer": 1.0
}

# Kategori Belirleme Sözlüğü (Anahtar kelimelere göre kategori eşleme)
KEYWORDS_TO_CATEGORY = {
    "starbucks": "Kahve",
    "kahve dünyası": "Kahve",
    "espresso": "Kahve",
    "netflix": "Eğlence",
    "spotify": "Eğlence",
    "sinema": "Eğlence",
    "migros": "Market",
    "carrefour": "Market",
    "şok": "Market",
    "bim": "Market",
    "steam": "Oyun",
    "epic games": "Oyun",
    "turkcell": "Fatura",
    "enerjisa": "Fatura"
}

def analyze_transaction(transaction: Transaction) -> AnalysisResult:
    desc_lower = transaction.description.lower()
    
    # Kategori Bulma
    category = "Diğer"
    for keyword, cat in KEYWORDS_TO_CATEGORY.items():
        if keyword in desc_lower:
            category = cat
            break
            
    # Kesinti Oranını ve Tutarını Hesaplama
    percentage = RULES.get(category, RULES["Diğer"])
    deduction = round(transaction.amount * (percentage / 100.0), 2)
    
    explanation = f"{category} kategorisindeki harcamanız için %{percentage} oranında birikim kesintisi uygulandı."
    
    return AnalysisResult(
        original_description=transaction.description,
        amount=transaction.amount,
        category=category,
        deduction_percentage=percentage,
        deduction_amount=deduction,
        explanation=explanation
    )
