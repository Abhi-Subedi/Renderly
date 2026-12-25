"""Model smoke tests on in-memory SQLite (no Docker/Postgres needed).

Verifies UUID PKs, timestamps, the User→Project relationship, and that
deleting a user cascades to their projects (ownership semantics).
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.models import Project, User  # noqa: F401  (registers both tables)


async def test_user_project_relationship_and_cascade():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    maker = async_sessionmaker(bind=engine, expire_on_commit=False)
    async with maker() as session:
        user = User(email="owner@example.com", display_name="Owner")
        session.add(user)
        await session.flush()
        project = Project(user_id=user.id, name="Chair render")
        session.add(project)
        await session.commit()

        assert user.id is not None
        assert project.created_at is not None

        result = await session.execute(select(Project).where(Project.user_id == user.id))
        assert result.scalar_one().name == "Chair render"

        await session.delete(user)
        await session.commit()
        count = await session.scalar(select(func.count()).select_from(Project))
        assert count == 0

    await engine.dispose()
