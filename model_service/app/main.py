from app.api import create_app
from app.bge_models import BgeModels
from app.config import Settings

# The models load before the server opens its port, so an open port means the service is ready.
app = create_app(BgeModels(Settings().model_device))
