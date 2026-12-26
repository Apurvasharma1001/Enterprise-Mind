"""The SQL that reads the facts of a project (SRS 3.5, D-16, D-57).

The Planner chooses what to read and names the project; it never writes SQL. Every query keeps only
projects whose team is in the scope, so a project outside it gives no rows.
"""

# Which of these names a question means is decided in project_names.py.
PROJECT_NAMES = """
SELECT
    p.id AS project_id, p.name AS project_name, t.name AS team_name,
    -- Two teams can each have a project of the same name.
    p.name || CASE WHEN count(*) OVER (PARTITION BY p.name) > 1
        THEN ' of the team ' || t.name ELSE '' END AS unique_name,
    array_remove(array_agg(r.owner || '/' || r.name ORDER BY r.owner, r.name), NULL)
        AS repository_names
FROM projects p
JOIN teams t ON t.id = p.team_id
LEFT JOIN project_repositories link ON link.project_id = p.id
LEFT JOIN repositories r ON r.id = link.repository_id
WHERE p.team_id = ANY(:team_ids)
GROUP BY p.id, t.id
ORDER BY p.name, t.name
"""

# The project, if its team is in the scope, and its repositories. The queries below read only what
# belongs to them, so none of them can read past the scope.
PROJECT_IN_SCOPE = """
WITH project AS (
    SELECT id FROM projects WHERE id = :project_id AND team_id = ANY(:team_ids)
), repository AS (
    SELECT
        r.id,
        r.owner || '/' || r.name AS repository_name,
        r.is_archived,
        r.pushed_at,
        r.last_synced_at,
        -- The commit that the facts come from, which is not known before the first sync ends.
        coalesce(r.last_synced_sha, r.default_branch) AS revision
    FROM project p
    JOIN project_repositories link ON link.project_id = p.id
    JOIN repositories r ON r.id = link.repository_id
)
"""

REPOSITORY_STATES = f"""{PROJECT_IN_SCOPE}
SELECT
    r.repository_name, r.is_archived, r.pushed_at, r.last_synced_at,
    (SELECT max(last_commit_at) FROM contributors WHERE repository_id = r.id) AS last_commit_at,
    issue.open_issues, issue.closed_issues,
    release.tag AS latest_release, release.published_at AS released_at
FROM repository r
CROSS JOIN LATERAL (
    SELECT
        count(*) FILTER (WHERE state = 'open') AS open_issues,
        count(*) FILTER (WHERE state = 'closed') AS closed_issues
    FROM issues
    WHERE repository_id = r.id AND NOT is_pull_request
) issue
LEFT JOIN LATERAL (
    SELECT tag, published_at FROM releases
    WHERE repository_id = r.id
    ORDER BY published_at DESC NULLS LAST
    LIMIT 1
) release ON true
ORDER BY r.repository_name
"""

MILESTONES = f"""{PROJECT_IN_SCOPE}
SELECT
    r.repository_name, m.title, m.state = 'open' AS is_open, m.open_issues, m.closed_issues,
    m.due_on
FROM repository r
JOIN milestones m ON m.repository_id = r.id
ORDER BY r.repository_name, m.due_on, m.title
"""

# The work that is planned. Other open issues of a public repository are mostly questions of its
# users, so these are only counted.
PLANNED_ISSUES = f"""{PROJECT_IN_SCOPE}
SELECT r.repository_name, m.title AS milestone, i.number, i.title
FROM repository r
JOIN milestones m ON m.repository_id = r.id AND m.state = 'open'
JOIN issues i ON i.repository_id = r.id AND i.milestone = m.title AND i.state = 'open'
WHERE NOT i.is_pull_request
ORDER BY r.repository_name, m.due_on, m.title, i.number
"""

CHECKLIST_ITEMS = f"""{PROJECT_IN_SCOPE}
SELECT r.repository_name, r.revision, c.path, c.line, c.text, c.is_done
FROM repository r
JOIN readme_checklist_items c ON c.repository_id = r.id
ORDER BY r.repository_name, c.path, c.line
"""

# A contributor is shown as a user only to those who may see that user; for everybody else only
# the name in git counts, which GitHub shows to the whole world.
PEOPLE = f"""{PROJECT_IN_SCOPE}
, visible_user AS (
    SELECT u.id, u.full_name, u.role, t.name AS team_name
    FROM users u
    LEFT JOIN teams t ON t.id = u.team_id
    WHERE u.id = ANY(:visible_user_ids)
), person AS (
    SELECT
        u.id AS user_id, u.full_name AS name, u.role, u.team_name, true AS is_declared_member,
        0 AS commit_count, NULL AS last_commit_at, NULL AS repository_name
    FROM project p
    JOIN project_members m ON m.project_id = p.id
    JOIN visible_user u ON u.id = m.user_id
    UNION ALL
    SELECT
        u.id, coalesce(u.full_name, c.git_name), u.role, u.team_name, false,
        c.commit_count, c.last_commit_at, r.repository_name
    FROM repository r
    JOIN contributors c ON c.repository_id = r.id
    LEFT JOIN visible_user u ON u.id = c.user_id
)
-- People without a user are told apart by their name in git, as many use several addresses.
SELECT
    name, role, team_name,
    bool_or(is_declared_member) AS is_declared_member,
    sum(commit_count) AS commit_count,
    max(last_commit_at) AS last_commit_at,
    array_remove(array_agg(DISTINCT repository_name), NULL) AS repository_names
FROM person
GROUP BY user_id, name, role, team_name
ORDER BY is_declared_member DESC, commit_count DESC, name
"""

TECHNOLOGIES = f"""{PROJECT_IN_SCOPE}
SELECT
    t.name, t.category, found.version, r.repository_name, r.revision, found.evidence_path AS path
FROM repository r
JOIN repo_technologies found ON found.repository_id = r.id
JOIN technologies t ON t.id = found.technology_id
ORDER BY t.category, t.name, r.repository_name, found.evidence_path
"""

DATASETS = f"""{PROJECT_IN_SCOPE}
SELECT
    d.name, d.kind, r.repository_name, r.revision, found.evidence_path AS path,
    found.evidence_line AS line
FROM repository r
JOIN repo_datasets found ON found.repository_id = r.id
JOIN datasets d ON d.id = found.dataset_id
ORDER BY d.name, r.repository_name, found.evidence_path
"""

# A folder counts at any depth: "tests" finds tests/test_login.py and backend/tests/conftest.py.
# CSV and other formats are no languages of the inventory, so the ending counts too.
FILES = f"""{PROJECT_IN_SCOPE}
SELECT r.repository_name, r.revision, f.path, f.language, f.size_bytes
FROM repository r
JOIN repo_files f ON f.repository_id = r.id
WHERE (
        CAST(:language AS text) IS NULL
        OR lower(:language) IN (lower(f.language), lower(split_part(f.path, '.', -1)))
    )
    AND (
        CAST(:folder AS text) IS NULL
        OR strpos('/' || lower(f.path), '/' || lower(:folder) || '/') > 0
    )
ORDER BY r.repository_name, f.path
"""
