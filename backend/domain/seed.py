"""Install a fictional elevator exercise and prior aggregate responses."""
PRIOR = {"lower": [(8, 4), (10, 4), (7, 5), (16, 6)],
         "middle": [(12, 7), (9, 6), (11, 8), (15, 12)],
         "upper": [(8, 6), (14, 11), (16, 12), (9, 7)]}


def seed(conn):
    conn.execute(
        "INSERT INTO elevator_canvasses (code,building_label,quorum_pct) VALUES "
        "('HARBOR-06','溪港六号楼意向演练',75) ON CONFLICT DO NOTHING"
    )
    conn.execute(
        "INSERT INTO residential_units (canvass_code,unit_ref,floor_no,use_kind,eligible,verified_by) VALUES "
        "('HARBOR-06','UNIT-H-201',2,'residential',true,'admin'),"
        "('HARBOR-06','UNIT-H-601',6,'residential',true,'admin'),"
        "('HARBOR-06','STORE-H-01',1,'non_residential',false,'admin') ON CONFLICT DO NOTHING"
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO previous_canvass_counts (code,floor_band,eligible,confirmed) VALUES (%s,%s,%s,%s) "
            "ON CONFLICT DO NOTHING",
            [(f"HF-{band.upper()}-{index:02}", band, eligible, confirmed)
             for band, totals in PRIOR.items() for index, (eligible, confirmed) in enumerate(totals, 1)],
        )
