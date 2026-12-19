from sqlalchemy.orm import Session
from typing import List, Optional
from models import MeasurementData

class MeasurementRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, measurement: MeasurementData) -> MeasurementData:
        self.db.add(measurement)
        self.db.commit()
        self.db.refresh(measurement)
        return measurement

    def get_by_model(self, model_id: int) -> List[MeasurementData]:
        return self.db.query(MeasurementData).filter(MeasurementData.plant_model_id == model_id).all()

    def get_by_period(self, model_id: int, period_name: str) -> Optional[MeasurementData]:
        return self.db.query(MeasurementData).filter(
            MeasurementData.plant_model_id == model_id,
            MeasurementData.period_name == period_name
        ).first()
