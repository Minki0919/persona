"""IntelliJ와 start-backend.ps1이 사용하는 로컬 Flask 진입점."""
from api import create_app

app = create_app()

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
