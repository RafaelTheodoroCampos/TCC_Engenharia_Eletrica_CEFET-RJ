import os

from dotenv import load_dotenv

load_dotenv()

PI_HOST = os.getenv("PI_HOST", "192.168.1.240")
PI_PORT = int(os.getenv("PI_PORT", "5000"))
PI_BASE_URL = f"http://{PI_HOST}:{PI_PORT}"
