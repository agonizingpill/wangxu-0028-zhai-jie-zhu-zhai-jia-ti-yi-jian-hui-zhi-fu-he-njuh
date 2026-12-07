"""Count only verified units with a currently valid receipt."""
from enum import StrEnum


class Band(StrEnum):
    LOWER = "lower"
    MIDDLE = "middle"
    UPPER = "upper"


def grouped_counts(conn, code):
    rows = conn.execute(
        "WITH live AS ("
        "SELECT CASE WHEN u.floor_no<=2 THEN 'lower' WHEN u.floor_no<=5 THEN 'middle' ELSE 'upper' END AS band,"
        " v.sentiment FROM residential_units u "
        "LEFT JOIN LATERAL (SELECT p.id,p.revoked FROM proxy_events p WHERE p.canvass_code=u.canvass_code "
        "AND p.unit_ref=u.unit_ref ORDER BY p.id DESC LIMIT 1) p ON true "
        "LEFT JOIN LATERAL (SELECT r.sentiment FROM canvass_receipts r WHERE r.canvass_code=u.canvass_code "
        "AND r.unit_ref=u.unit_ref AND (r.proxy_event IS NULL OR (NOT p.revoked AND r.proxy_event=p.id)) "
        "ORDER BY r.id DESC LIMIT 1) v ON true WHERE u.canvass_code=%s AND u.eligible) "
        "SELECT band,count(*) AS eligible,count(sentiment) AS confirmed, "
        "count(*) FILTER (WHERE sentiment='support') AS support, "
        "count(*) FILTER (WHERE sentiment='oppose') AS oppose, "
        "count(*) FILTER (WHERE sentiment='abstain') AS abstain FROM live GROUP BY band ORDER BY band",
        (code,),
    ).fetchall()
    return rows


def totals(counts):
    return {metric: sum(row[metric] for row in counts)
            for metric in ("eligible", "confirmed", "support", "oppose", "abstain")}
