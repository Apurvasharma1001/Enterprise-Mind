# Importing this package puts every table on Base.metadata, which Alembic and the tests compare
# against the database.
from app.db.models.audit_entry import AuditEntry
from app.db.models.base import Base
from app.db.models.chat import (
    AnswerCitation,
    AnswerFeedback,
    ChatMessage,
    ChatSession,
    Rating,
)
from app.db.models.contributor import ContributorFile, RepositoryContributor
from app.db.models.dataset import Dataset, RepositoryDataset
from app.db.models.github_activity import Issue, Milestone, Release
from app.db.models.organization import Department, Organization, Team
from app.db.models.project import Project, ProjectMember, ProjectStatus
from app.db.models.readme_checklist_item import ReadmeChecklistItem
from app.db.models.repository import ProjectRepository, Repository, SyncStatus
from app.db.models.repository_file import RepositoryFile
from app.db.models.sync_job import SyncJob, SyncJobStatus, SyncReason
from app.db.models.technology import RepositoryTechnology, Technology
from app.db.models.user import Role, User, UserCommitIdentity

__all__ = [
    "AnswerCitation",
    "AnswerFeedback",
    "AuditEntry",
    "Base",
    "ChatMessage",
    "ChatSession",
    "ContributorFile",
    "Dataset",
    "Department",
    "Issue",
    "Milestone",
    "Organization",
    "Project",
    "ProjectMember",
    "ProjectRepository",
    "ProjectStatus",
    "Rating",
    "ReadmeChecklistItem",
    "Release",
    "Repository",
    "RepositoryContributor",
    "RepositoryDataset",
    "RepositoryFile",
    "RepositoryTechnology",
    "Role",
    "SyncJob",
    "SyncJobStatus",
    "SyncReason",
    "SyncStatus",
    "Team",
    "Technology",
    "User",
    "UserCommitIdentity",
]
