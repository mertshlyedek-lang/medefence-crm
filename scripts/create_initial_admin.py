"""İlk (bootstrap) Admin kullanıcısını oluşturmak için komut satırı script'i.

Sistemde henüz hiç kullanıcı yokken giriş (login) yapılabilmesi için en az
bir Admin kullanıcısının veritabanına elle eklenmesi gerekir. Bu script bu
amaçla kullanılır ve tekrar çalıştırıldığında aynı kullanıcı adını
tekrar oluşturmaz.

Kullanım:
    python scripts/create_initial_admin.py --username admin --password "GucluBirSifre123!" --full-name "Sistem Yöneticisi"
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal  # noqa: E402
from app.models.user import UserRole  # noqa: E402
from app.schemas.user import UserCreate  # noqa: E402
from app.services.user_service import create_user, get_user_by_username  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="İlk Admin kullanıcısını oluşturur.")
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--full-name", required=True)
    parser.add_argument("--email", default=None)
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if get_user_by_username(db, args.username) is not None:
            print(f"'{args.username}' kullanıcı adı zaten mevcut, işlem atlandı.")
            return

        user = create_user(
            db,
            UserCreate(
                full_name=args.full_name,
                username=args.username,
                email=args.email,
                password=args.password,
                role=UserRole.ADMIN,
            ),
        )
        print(f"Admin kullanıcısı oluşturuldu: {user.username} ({user.id})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
