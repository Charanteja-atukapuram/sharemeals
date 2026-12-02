# ML modules

- `backend/app/ml/food_classifier.py`: TF-IDF + Logistic Regression once >=20 real donor-selected labels and >=2 categories exist; keyword cold-start before then.
- `backend/app/ml/demand_forecast.py`: Random Forest vs Gradient Boosting on real NGO demand observations; baseline before >=30 records; Joblib persistence after training.
- `backend/app/services/matching.py`: configurable weighted suitability score; this is an explainable ranking algorithm, not a trained model.
- `backend/app/services/eligibility.py`: deterministic food eligibility rules; not ML and not a food-safety certification.

No fabricated training dataset is included. Future work should add time-aware cross-validation, feature monitoring, model versioning, drift checks and retraining controls.
