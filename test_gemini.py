
import tomllib
import requests

# Read Gemini configuration
with open(".streamlit/secrets.toml", "rb") as file:
    secrets = tomllib.load(file)

api_key = secrets["GEMINI_API_KEY"]
model = secrets.get("GEMINI_MODEL", "gemini-2.5-flash")

if not api_key or api_key == "your-gemini-api-key":
    print("ERROR: Gemini API key is missing.")
    raise SystemExit

# Test Gemini connection
url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

headers = {
    "x-goog-api-key": api_key,
    "Content-Type": "application/json"
}

data = {
    "contents": [
        {
            "parts": [
                {"text": "Reply with: Gemini connection successful"}
            ]
        }
    ]
}

try:
    response = requests.post(
        url,
        headers=headers,
        json=data,
        timeout=30
    )

    print("HTTP STATUS:", response.status_code)

    if response.status_code == 200:
        print("SUCCESS! Gemini API is working.")
        print(response.json()["candidates"][0]["content"]["parts"][0]["text"])
    else:
        print("Gemini API error:")
        print(response.text[:1500])

except Exception as error:
    print("Connection error:", error)
