"""Public deployment settings for the Weather PythonAnywhere account."""
from pathlib import Path

REPOSITORY = "tanishqmudaliar/Weather-Monitoring-System"
BRANCH = "master"
ROOT = Path(__file__).resolve().parent
WSGI = Path("/var/www/tanishqmudaliar_pythonanywhere_com_wsgi.py")
STATE = Path.home() / ".weather-deploy"
