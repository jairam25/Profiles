Python
from flask import Flask

app = Flask(__name__)


@app.route("/")
def home():
    return "Flask is running on Vercel. Ready for iggrab routes."
