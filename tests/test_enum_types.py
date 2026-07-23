"""Native PostgreSQL ENUM sütunlarının `.value` (küçük harf) tabanlı
çalıştığını doğrulayan regresyon testleri.

Arka plan: SQLAlchemy `Enum(SomeEnum, ...)` varsayılan olarak Python enum
üyesinin `.name` özelliğini (örn. "ADMIN") veritabanına yazar. Ancak bu
projenin Alembic migrasyonları, PostgreSQL native ENUM tiplerini üyelerin
`.value` değerleriyle (örn. "admin") oluşturur. Bu tutarsızlık SQLite
testlerinde (CHECK constraint isim bazlı üretildiği için) fark edilmez, ama
gerçek PostgreSQL'e karşı her INSERT/UPDATE'te
`psycopg2.errors.InvalidTextRepresentation` hatasına yol açar — ki bu da
üretimde (örn. Render) hiçbir kullanıcının oluşturulamamasına/giriş
yapamamasına sebep olmuştu.

Bu testler, `app/db/enum_types.PgEnum` yardımcısının doğru kullanıldığını ve
ileride eklenecek enum sütunlarının aynı tuzağa düşmediğini garanti eder.
"""
from app.models.excel_log import ExcelLog, ExcelLogStatus, ExcelOperationType
from app.models.lot_sequence import LotSequence
from app.models.production_lot import (
    CaliberEnum,
    LotSource,
    LotStatus,
    ProductionLot,
    ShiftEnum,
)
from app.models.user import User, UserRole


def _assert_column_uses_values(column, enum_cls) -> None:
    db_values = list(column.type.enums)
    expected_values = [member.value for member in enum_cls]
    assert db_values == expected_values, (
        f"{column} sütunu '.value' yerine '.name' kullanıyor gibi görünüyor: "
        f"db={db_values} beklenen={expected_values}"
    )
    # Ekstra güvence: hiçbir üyenin adı (örn. 'ADMIN'), değeriyle aynı
    # olmadığı sürece db_values içinde büyük harfli bir isim olmamalı.
    for member in enum_cls:
        if member.name != member.value:
            assert member.name not in db_values


def test_user_role_enum_uses_values():
    _assert_column_uses_values(User.__table__.c.role, UserRole)


def test_production_lot_enum_columns_use_values():
    _assert_column_uses_values(ProductionLot.__table__.c.caliber, CaliberEnum)
    _assert_column_uses_values(ProductionLot.__table__.c.shift, ShiftEnum)
    _assert_column_uses_values(ProductionLot.__table__.c.status, LotStatus)
    _assert_column_uses_values(ProductionLot.__table__.c.source, LotSource)


def test_lot_sequence_shift_enum_uses_values():
    _assert_column_uses_values(LotSequence.__table__.c.shift, ShiftEnum)


def test_excel_log_enum_columns_use_values():
    _assert_column_uses_values(
        ExcelLog.__table__.c.operation_type, ExcelOperationType
    )
    _assert_column_uses_values(ExcelLog.__table__.c.status, ExcelLogStatus)


def test_seeded_admin_role_round_trips_via_orm(db_session):
    """`seed_default_admin` ile oluşturulan kullanıcının rolünün, ORM'den
    tekrar okunduğunda hâlâ `UserRole.ADMIN` olduğunu doğrular (gerçek bir
    PostgreSQL enum uyumsuzluğu bu testte de INSERT anında patlar)."""
    from app.services.user_service import seed_default_admin

    seed_default_admin(db_session)
    db_session.expire_all()

    user = db_session.query(User).filter(User.username == "admin").one()
    assert user.role == UserRole.ADMIN
