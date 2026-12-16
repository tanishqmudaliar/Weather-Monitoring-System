"""Import snippet for /var/www/tanishqmudaliar_pythonanywhere_com_wsgi.py."""
import sys

source = "/home/tanishqmudaliar/Weather-Monitoring-System"
if source not in sys.path:
    sys.path.insert(0, source)

from app import app as application
