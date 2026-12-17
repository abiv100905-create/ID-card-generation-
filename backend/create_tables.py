
import models
from database import Base, engine

Base.metadata.create_all(bind=engine)

print("AIGONIC database tables created successfully!")
