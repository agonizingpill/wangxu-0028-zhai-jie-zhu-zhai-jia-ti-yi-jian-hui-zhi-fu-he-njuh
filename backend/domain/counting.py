"""Count one effective opinion per reviewed household.

Only households whose review slot is ``confirmed`` contribute a sentiment.
Households still awaiting verification are reported as ``pending`` and are
deliberately excluded from support, oppose and abstain counts.
"""
from enum import StrEnum


class Band(StrEnum):
    LOWER = "lower"
    MIDDLE = "middle"
    UPPER = "upper"


def grouped_counts(conn, code):
    return conn.execute(
        "WITH live AS ("
        "SELECT CASE WHEN u.floor_no<=2 THEN 'lower' WHEN u.floor_no<=5 THEN 'middle' ELSE 'upper' END AS band,"
        "COALESCE(h.status,'pending') AS status, l.sentiment "
        "FROM residential_units u "
        "LEFT JOIN household_reviews h ON h.canvass_code=u.canvass_code AND h.unit_ref=u.unit_ref "
        "LEFT JOIN household_review_ledger l ON l.id=h.ledger_id "
        "WHERE u.canvass_code=%s AND u.eligible) "
        "SELECT band,count(*) AS eligible,"
        "count(*) FILTER (WHERE status='confirmed') AS confirmed,"
        "count(*) FILTER (WHERE status='pending') AS pending,"
        "count(*) FILTER (WHERE sentiment='support') AS support,"
        "count(*) FILTER (WHERE sentiment='oppose') AS oppose,"
        "count(*) FILTER (WHERE sentiment='abstain') AS abstain "
        "FROM live GROUP BY band ORDER BY band",
        (code,),
    ).fetchall()


def totals(counts):
    return {metric: sum(row[metric] for row in counts)
            for metric in ("eligible", "confirmed", "pending", "support", "oppose", "abstain")}
