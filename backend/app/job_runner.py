from app import create_app
from app.services.intake_queue import run_forever

if __name__ == "__main__":
    app = create_app()
    print("Runner antrian intake berjalan.")

    with app.app_context():
        try:
            run_forever()
        except KeyboardInterrupt:
            print("\nRunner dihentikan.")
