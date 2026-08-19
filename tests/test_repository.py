"""Тесты CRUD-репозитория и ограничений владения операциями."""

from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from app.database.database import (
    create_engine_from_url,
    create_session_factory,
    init_db,
)
from app.database.models import TransactionType
from app.repositories.transaction_repository import TransactionRepository


def test_user_is_created_once_and_metadata_is_updated(session: Session):
    repository = TransactionRepository(session)

    first = repository.ensure_user(1001, username="old", first_name="Анна")
    session.commit()
    second = repository.ensure_user(1001, username="new", first_name="Анна")
    session.commit()

    assert first.id == second.id
    assert second.username == "new"
    assert repository.get_user_by_telegram_id(1001).id == first.id


def test_repository_complete_crud(session: Session):
    repository = TransactionRepository(session)
    user = repository.ensure_user(1001)
    created = repository.create_transaction(
        user_id=user.id,
        amount=Decimal("1200.50"),
        transaction_type=TransactionType.EXPENSE,
        description="продукты",
    )
    session.commit()

    loaded = repository.get_transaction(user.id, created.id)
    assert loaded is not None
    assert loaded.amount == Decimal("1200.50")
    assert repository.list_transactions(user.id) == [loaded]

    updated = repository.update_transaction(
        user_id=user.id,
        transaction_id=created.id,
        amount=Decimal("999.99"),
        transaction_type=TransactionType.INCOME,
        description="возврат",
    )
    session.commit()
    assert updated is not None
    assert updated.amount == Decimal("999.99")
    assert updated.type == TransactionType.INCOME
    assert updated.description == "возврат"

    assert repository.delete_transaction(user.id, created.id) is True
    session.commit()
    assert repository.get_transaction(user.id, created.id) is None


def test_repository_does_not_cross_user_boundary(session: Session):
    repository = TransactionRepository(session)
    owner = repository.ensure_user(1001)
    stranger = repository.ensure_user(2002)
    transaction = repository.create_transaction(
        owner.id,
        Decimal("350.00"),
        TransactionType.EXPENSE,
        "кофе",
    )
    session.commit()

    assert repository.get_transaction(stranger.id, transaction.id) is None
    assert repository.list_transactions(stranger.id) == []
    assert repository.delete_transaction(stranger.id, transaction.id) is False
    assert repository.get_transaction(owner.id, transaction.id) is not None


def test_sqlite_file_persists_between_engine_instances(tmp_path: Path):
    database_path = (tmp_path / "persistent.db").as_posix()
    database_url = "sqlite:///{}".format(database_path)
    first_engine = create_engine_from_url(database_url)
    init_db(first_engine)
    first_factory = create_session_factory(first_engine)
    with first_factory() as first_session:
        repository = TransactionRepository(first_session)
        user = repository.ensure_user(1001)
        repository.create_transaction(
            user.id,
            Decimal("75.25"),
            TransactionType.INCOME,
            "возврат",
        )
        first_session.commit()
    first_engine.dispose()

    second_engine = create_engine_from_url(database_url)
    second_factory = create_session_factory(second_engine)
    with second_factory() as second_session:
        repository = TransactionRepository(second_session)
        user = repository.get_user_by_telegram_id(1001)
        assert user is not None
        transactions = repository.list_transactions(user.id)
        assert len(transactions) == 1
        assert transactions[0].amount == Decimal("75.25")
    second_engine.dispose()
