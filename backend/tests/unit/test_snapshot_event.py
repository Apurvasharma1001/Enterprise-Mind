from app.db.models import SyncJob
from app.github.cloner import ChangedPaths
from app.workers.sync_worker import MAX_SNAPSHOT_BYTES, build_snapshot

JOB = SyncJob(id=5, repository_id=7)
HEAD_SHA = "0123456789abcdef0123456789abcdef01234567"


def test_snapshot_lists_the_changed_and_deleted_paths() -> None:
    changes = ChangedPaths(changed=["README.md"], deleted=["data/sales.csv"])

    snapshot = build_snapshot(JOB, HEAD_SHA, changes)

    assert (snapshot.full_rebuild, snapshot.changed_paths, snapshot.deleted_paths) == (
        False,
        ["README.md"],
        ["data/sales.csv"],
    )


def test_snapshot_whose_lists_kafka_would_refuse_asks_for_a_full_rebuild() -> None:
    # A thousand paths of a thousand characters make a message of more than MAX_SNAPSHOT_BYTES.
    long_paths = [f"data/{number:04}/{'x' * 990}.csv" for number in range(1_000)]
    assert len("".join(long_paths)) > MAX_SNAPSHOT_BYTES

    snapshot = build_snapshot(JOB, HEAD_SHA, ChangedPaths(changed=long_paths, deleted=[]))

    assert (snapshot.full_rebuild, snapshot.changed_paths) == (True, [])
