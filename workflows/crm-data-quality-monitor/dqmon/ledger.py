"""The findings ledger: one row per (rule, record), with an age, across days."""


class Ledger:
    def __init__(self):
        self.rows = {}      # finding_id -> row
        self.open_ids = set()

    def update(self, day, current, auto_fixed, causes):
        """current: findings present after the day's fixes. auto_fixed: findings seen before the fixes that the fixes cleared.
        causes: dict with sets 'edit' (finding ids an owner edit targeted), 'merge' (record ids touched by a merge)."""
        now = {f["finding_id"]: f for f in current}
        d = day.isoformat()
        for fid_, f in now.items():
            row = self.rows.get(fid_)
            if row is None:
                self.rows[fid_] = row = {"finding_id": fid_, "rule_id": f["rule_id"], "object": f["object"], "record": f["record"],
                                         "score_object": f["score_object"], "score_record": f["score_record"], "severity": f["severity"],
                                         "owner": f["owner"], "detail": f["detail"], "first_seen": d, "episode_start": d, "last_seen": d,
                                         "episodes": 1, "status": "open", "closed_on": "", "closed_by": ""}
            elif row["status"] != "open":
                row.update(status="open", episode_start=d, closed_on="", closed_by="", episodes=row["episodes"] + 1)
            row.update(last_seen=d, owner=f["owner"], detail=f["detail"], severity=f["severity"])
        af = {f["finding_id"] for f in auto_fixed}
        for fid_ in sorted(self.open_ids - set(now)):
            row = self.rows[fid_]
            by = ("auto-fix" if fid_ in af else "owner" if fid_ in causes.get("edit", ())
                  else "merge" if _touched(row, causes.get("merge", ())) else "other change")
            row.update(status="closed", closed_on=d, closed_by=by)
        for f in auto_fixed:
            fid_ = f["finding_id"]
            if fid_ in now:
                continue
            row = self.rows.get(fid_)
            if row is None:
                self.rows[fid_] = row = {"finding_id": fid_, "rule_id": f["rule_id"], "object": f["object"], "record": f["record"],
                                         "score_object": f["score_object"], "score_record": f["score_record"], "severity": f["severity"],
                                         "owner": f["owner"], "detail": f["detail"], "first_seen": d, "episode_start": d, "last_seen": d,
                                         "episodes": 1, "status": "closed", "closed_on": d, "closed_by": "auto-fix"}
            elif fid_ not in self.open_ids:
                row.update(status="closed", closed_on=d, closed_by="auto-fix", last_seen=d, episodes=row["episodes"] + 1)
        self.open_ids = {i for i in now}

    def age(self, fid_, day):
        row = self.rows[fid_]
        from datetime import date
        return (day - date.fromisoformat(row["episode_start"])).days + 1


def _touched(row, ids):
    return any(x in ids for x in row["record"].split("|"))
