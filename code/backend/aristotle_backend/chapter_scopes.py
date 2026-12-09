"""Chapter projection SQL shared with migration 0004 and its offline renderer."""

POSTGRES_MEMBERS = """
WITH members AS (
    SELECT chapter_id, json_agg(id ORDER BY CAST(data ->> 'order' AS INTEGER), id) AS ids
    FROM curriculum_points WHERE data ->> 'status' = 'published' GROUP BY chapter_id
)
"""
SQLITE_MEMBERS = """
WITH members AS (
    SELECT chapter_id, json_group_array(id) AS ids FROM (
        SELECT chapter_id, id FROM curriculum_points WHERE data ->> 'status' = 'published'
        ORDER BY chapter_id, CAST(data ->> 'order' AS INTEGER), id
    ) GROUP BY chapter_id
)
"""
PUBLISH = """
INSERT INTO learning_scopes (id, title, knowledge_ids, published, description)
SELECT CASE WHEN substr(c.id, 1, 11) IN ('DS-chapter-', 'CO-chapter-', 'OS-chapter-', 'CN-chapter-')
       THEN 'resource-' || substr(c.id, 1, 2) || '-' || substr(c.id, 12)
       ELSE 'chapter-' || c.id END,
       (s.data ->> 'name') || ' · ' || (c.data ->> 'name'),
       m.ids, true, '初诊按本章已发布知识点及认知维度分段出题。'
FROM curriculum_chapters c JOIN curriculum_subjects s ON s.id = c.subject_id
JOIN members m ON m.chapter_id = c.id
WHERE c.data ->> 'status' = 'published' AND s.data ->> 'status' = 'published'
ON CONFLICT (id) DO UPDATE SET title = excluded.title, knowledge_ids = excluded.knowledge_ids,
    published = excluded.published, description = excluded.description
"""


def chapter_scope_sql(dialect):
    members = POSTGRES_MEMBERS if dialect == "postgresql" else SQLITE_MEMBERS
    return (
        "UPDATE learning_scopes SET published = false WHERE EXISTS (SELECT 1 FROM curriculum_subjects)",
        members + PUBLISH,
    )


def upgrade_scope_sql(dialect):
    return (
        # Keep the original two-point demo scope ID and its learning history.
        """
        INSERT INTO learning_scopes (id, title, knowledge_ids, published, description)
        SELECT 'demo-stack-operations', '数据结构 · 栈操作（演示章）', '["stack_ops"]', true, '覆盖栈操作与分析。'
        FROM learning_scopes WHERE id = 'stack-analysis' AND published
        AND NOT EXISTS (SELECT 1 FROM curriculum_subjects)
        ON CONFLICT (id) DO NOTHING
        """,
        """
        UPDATE learning_scopes SET title = '数据结构 · 线性结构与栈（演示章）', description = '覆盖线性结构和栈的概念。'
        WHERE id = 'stack' AND NOT EXISTS (SELECT 1 FROM curriculum_subjects)
        """,
        "UPDATE learning_scopes SET published = false WHERE id IN ('foundations', 'stack-analysis')",
        *chapter_scope_sql(dialect),
    )
