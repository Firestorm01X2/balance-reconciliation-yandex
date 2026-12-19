from sqlalchemy.orm import Session
from typing import List, Optional
from models import PlantModel

class PlantModelRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, model: PlantModel) -> PlantModel:
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return model

    def get_all(self) -> List[PlantModel]:
        return self.db.query(PlantModel).all()

    def get_by_id(self, model_id: int) -> Optional[PlantModel]:
        return self.db.query(PlantModel).filter(PlantModel.id == model_id).first()
