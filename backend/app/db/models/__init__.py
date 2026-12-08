# Importing this package puts every table on Base.metadata, which Alembic and the tests compare
# against the database.
from app.db.models.base import Base
from app.db.models.organization import Department, Organization, Team
from app.db.models.project import Project, ProjectMember, ProjectStatus
from app.db.models.repository import ProjectRepository, Repository, SyncStatus
from app.db.models.user import Role, User, UserCommitIdentity

__all__ = [
    "Base",
    "Department",
    "Organization",
    "Project",
    "ProjectMember",
    "ProjectRepository",
    "ProjectStatus",
    "Repository",
    "Role",
    "SyncStatus",
    "Team",
    "User",
    "UserCommitIdentity",
]
