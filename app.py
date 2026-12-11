from flask import Flask

app = Flask(__name__, static_folder="static", static_url_path="")


@app.get("/api/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(debug=True)
