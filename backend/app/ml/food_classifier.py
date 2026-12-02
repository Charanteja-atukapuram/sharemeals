"""NLP food-category classification with a transparent cold-start fallback.

Once 20 or more real donor-selected labels across at least two categories exist,
a TF-IDF + Logistic Regression classifier is trained on those corrections.
Before that threshold, a small keyword baseline suggests a category with explicit
confidence and asks the donor to confirm it. Category prediction never assesses safety.
"""
import re
from collections import Counter
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

KEYWORDS = {
    "meals": {"rice", "pulao", "biryani", "meal", "curry", "dal", "sambar", "khichdi", "lunch", "dinner"},
    "bakery": {"bread", "cake", "bun", "pastry", "croissant", "muffin", "biscuit"},
    "fruits": {"fruit", "apple", "banana", "orange", "grapes", "mango", "watermelon"},
    "vegetables": {"vegetable", "tomato", "potato", "carrot", "spinach", "beans", "onion"},
    "dairy": {"milk", "curd", "yogurt", "cheese", "paneer", "butter"},
    "protein": {"egg", "chicken", "fish", "mutton", "meat", "tofu"},
}

def classify_food(text: str, examples: list[dict] | None = None) -> dict:
    examples = examples or []
    labels = {x["category"] for x in examples}
    if len(examples) >= 20 and len(labels) >= 2:
        model = Pipeline([("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=1000, sublinear_tf=True)), ("classifier", LogisticRegression(max_iter=500, class_weight="balanced"))])
        model.fit([x["description"] for x in examples], [x["category"] for x in examples])
        probabilities = model.predict_proba([text or ""])[0]
        idx = int(probabilities.argmax())
        return {"category": str(model.classes_[idx]), "confidence": round(float(probabilities[idx]), 2), "method": "tfidf_logistic_regression", "training_rows": len(examples), "message": "Learned from donor-selected category labels. Confirm or change the suggestion; this is not a food-safety assessment."}
    tokens = re.findall(r"[a-z]+", (text or "").lower())
    counts = Counter(category for token in tokens for category, words in KEYWORDS.items() if token in words)
    if not counts:
        return {"category": "other", "confidence": 0.0, "method": "cold_start_fallback", "training_rows": len(examples), "message": "No reliable category signal found. Please select the category manually."}
    category, score = counts.most_common(1)[0]
    confidence = min(0.95, 0.55 + 0.12 * (score - 1))
    return {"category": category, "confidence": round(confidence, 2), "method": "keyword_cold_start", "training_rows": len(examples), "message": "Cold-start suggestion. Donor can change it; this is not a food-safety assessment."}
