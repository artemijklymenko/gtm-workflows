"""Run one metric definition written in SQL against the same data the pack reads.

    python workflows/funnel-reporting/run_sql.py 04_win_rate
    python workflows/funnel-reporting/run_sql.py          (lists the files)
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from funnelpack import sqlrun  # noqa: E402


def format_table(columns, rows):
    cells = [[("" if v is None else ("%.4f" % v if isinstance(v, float) else str(v))) for v in r] for r in rows]
    widths = [max([len(c)] + [len(r[i]) for r in cells]) for i, c in enumerate(columns)]
    lines = ["  ".join(c.ljust(w) for c, w in zip(columns, widths)), "  ".join("-" * w for w in widths)]
    lines += ["  ".join(v.ljust(w) for v, w in zip(r, widths)) for r in cells]
    return "\n".join(lines)


def main(argv):
    if len(argv) != 1:
        print("Usage: python workflows/funnel-reporting/run_sql.py <file>. Files:")
        for name in sqlrun.metric_files():
            print("  " + name)
        return 0 if not argv else 2
    try:
        con = sqlrun.connect()
        columns, rows = sqlrun.run_file(con, argv[0])
    except FileNotFoundError as e:
        print("STOPPED: %s" % e)
        return 2
    print(format_table(columns, rows))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
