from types import SimpleNamespace
from sqlalchemy import Boolean, Column, Float, Integer, String
from sqlalchemy.ext.automap import automap_base


def build_models(engine):
    base = automap_base()

    class ExerciseLog(base):
        __tablename__ = 'ExerciseLog'
        rir = Column(Integer, nullable=True)
        pain = Column(Boolean, nullable=False, default=False, server_default='0')
        distance = Column(Float, nullable=True)
        heart_rate = Column(Integer, nullable=True)
        body_weight_kg = Column(Float, nullable=True)

    class MealLog(base):
        __tablename__ = 'MealLog'
        is_cheat_day = Column(Boolean, nullable=False, default=False, server_default='0')

    class BodyComposition(base):
        __tablename__ = 'BodyComposition'
        age = Column(Integer, nullable=True)
        sex = Column(String(10), nullable=True)

    base.prepare(autoload_with=engine)
    return SimpleNamespace(**dict(base.classes), ExerciseLog=ExerciseLog, MealLog=MealLog, BodyComposition=BodyComposition)
