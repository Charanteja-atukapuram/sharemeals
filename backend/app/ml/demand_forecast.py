from datetime import datetime, timedelta, timezone
import numpy as np
from pathlib import Path
import joblib
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error

class DemandForecaster:
    """Trains only on real recorded NGO demand observations; never creates fake history."""
    MIN_ROWS = 30
    def forecast(self, observations: list[dict], days_ahead: int = 7) -> dict:
        if len(observations) < self.MIN_ROWS:
            recent = [int(x["quantity"]) for x in observations[-7:]]
            baseline = float(np.mean(recent)) if recent else None
            return {
                "status": "insufficient_history", "model": "transparent_baseline",
                "predicted_daily_quantity": round(baseline, 2) if baseline is not None else None,
                "days_ahead": days_ahead, "training_rows": len(observations),
                "minimum_rows_required": self.MIN_ROWS,
                "message": "Not enough real demand history to train Random Forest or Gradient Boosting. Record at least 30 observations; no synthetic data or accuracy claims are used."
            }
        dates = [x["observed_for"] for x in observations]
        quantities = np.array([int(x["quantity"]) for x in observations], dtype=float)
        X = np.array([[d.weekday(), d.month, d.day, d.hour] for d in dates], dtype=float)
        split = max(1, int(len(X) * 0.8))
        X_train, X_test, y_train, y_test = X[:split], X[split:], quantities[:split], quantities[split:]
        if len(X_test) == 0:
            return {"status": "insufficient_history", "model": "transparent_baseline", "training_rows": len(observations), "message": "A held-out evaluation set is not available yet."}
        rf = RandomForestRegressor(n_estimators=150, random_state=42, min_samples_leaf=2)
        gb = GradientBoostingRegressor(random_state=42)
        rf.fit(X_train, y_train); gb.fit(X_train, y_train)
        rf_mae = mean_absolute_error(y_test, rf.predict(X_test)); gb_mae = mean_absolute_error(y_test, gb.predict(X_test))
        chosen = rf if rf_mae <= gb_mae else gb
        artifact_dir = Path(__file__).resolve().parent / "artifacts"
        artifact_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump({"model": chosen, "model_name": "RandomForestRegressor" if chosen is rf else "GradientBoostingRegressor", "training_rows": len(observations), "mae": float(min(rf_mae, gb_mae))}, artifact_dir / "demand_forecast.joblib")
        now = datetime.now(timezone.utc)
        future = [[(now + timedelta(days=i)).weekday(), (now + timedelta(days=i)).month, (now + timedelta(days=i)).day, now.hour] for i in range(1, days_ahead + 1)]
        return {"status": "trained", "model": "RandomForestRegressor" if chosen is rf else "GradientBoostingRegressor", "predictions": [round(float(x), 2) for x in chosen.predict(np.array(future))], "days_ahead": days_ahead, "training_rows": len(observations), "evaluation": {"mae": round(float(min(rf_mae, gb_mae)), 3), "rmse": round(float(np.sqrt(mean_squared_error(y_test, chosen.predict(X_test)))), 3)}, "message": "Metrics are measured on a chronological holdout from recorded observations."}
