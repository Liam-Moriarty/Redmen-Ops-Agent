import os

os.environ["REDMEN_OPS_GEMINI"] = "off"
os.environ.pop("GOOGLE_API_KEY", None)
os.environ.pop("GEMINI_API_KEY", None)
