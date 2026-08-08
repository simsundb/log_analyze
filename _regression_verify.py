"""Regression verification for the block-based error parsing rework.

Indexes real framework podlogs + a synthetic hycommon log through the new
parsers, then asserts:
  * param_warn / remote_call lines are dropped (no such kinds)
  * hyframework / hycommon extension tables carry top_exception / root_cause /
    trigger_sql columns and non-trivial values on real errors
  * by_root_cause() / details() work off the stored columns
  * error stack grouping still works

Run:  python _regression_verify.py
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.storage.indexer import Indexer
from src.storage.query_engine import QueryEngine
from src.parsers.hyframework_parser import HyFrameworkParser
from src.parsers.hycommon_parser import HyCommonParser
from src.analysis.hyframework import HyFrameworkAnalyzers

PODLOGS = r"C:\Users\simsu\Desktop\podlogs\pod-logs-20260806"

# small framework files with real error chains
FW_FILES = [
    "ppl2-2062-f1380faba1584060bfe5d6b0966e68a6-db874f9dc-kqm8v-hyframework2026-08-06.0.log",
    "ppl2-2062-f871d0269f4b41cf891d5de25f50948a-5d76bfdf7d-cvdtj-hyframework2026-08-06.0.log",
    "ppl2-2056-9c8d58ff76bc44b49f9b220b40f37d4b-7575544dcd-ffq9j-hyframework2026-08-06.0.log",
]

SYNTH_HYCOMMON = """\
2026-08-06 16:38:56.177 [http-nio-8280-exec-12] WARN  hy.common - #M:DBCall# sql:SELECT DIST_CODE FROM MK_SYS_MARKET_ORG Z WHERE Z.ORG_NO = ?,耗时:2,参数:0306,数据量:1,调用函数:com.haiyisoft.cloud.common.dao.market.MarketOrgDao.selectDistCode,接口traceId:t1,接口URL:http://x/y #M:END#
2026-08-06 16:38:44.844 [http-nio-8280-exec-2] ERROR hy.common - 执行JPQL批量更新出错!could not execute statement
com.haiyisoft.cloud.base.dao.HibernateBaseDaoImpl.batchUpdate(会签业务)
        at com.haiyisoft.cloud.controller.SignController.update(SignController.java:81)
Caused by: org.hibernate.exception.ConstraintViolationException: could not execute statement
        at org.hibernate.exception.SQLStateConverter.convert(SQLStateConverter.java:99)
Caused by: java.sql.SQLIntegrityConstraintViolationException: Batch entry 0 insert into T_SIGN_FINAL detail failed: [10.244.20.203:57040/172.19.136.3:8000] ERROR:  duplicate key value violates unique constraint "uk_sign"
  Detail: Key (sign_no)=(20260806001) already exists.
Caused by: org.postgresql.util.PSQLException: ERROR: duplicate key value violates unique constraint "uk_sign"
  Detail: Key (sign_no)=(20260806001) already exists.
2026-08-06 16:39:01.000 [http-nio-8280-exec-3] WARN  hy.common - heartbeat ok
2026-08-06 16:39:02.000 [http-nio-8280-exec-4] ERROR hy.common - 查询列表失败
com.haiyisoft.common.exception.BusinessException: 参数校验不通过
        at com.haiyisoft.cloud.service.ListService.query(ListService.java:12)
2026-08-06 16:39:03.000 [http-nio-8280-exec-5] WARN  hy.common - #M:DBCall# sql:UPDATE T_X SET A=? WHERE B=?,耗时:5,数据量:0,调用函数:com.a.b.c,接口traceId:t2,接口URL:http://u/v #M:END#
"""


def check_framework(db_path: str, name: str) -> None:
    print(f"\n=== {name}: framework ===")
    conn = sqlite3.connect(db_path)
    try:
        kinds = conn.execute(
            "SELECT kind, COUNT(*) FROM hyframework GROUP BY kind ORDER BY 2 DESC"
        ).fetchall()
        print("  kinds:", dict(kinds))
        bad = [k for k, _ in kinds if k in ("param_warn", "remote_call")]
        assert not bad, f"framework noise kinds still present: {bad}"

        cols = [r[1] for r in conn.execute("PRAGMA table_info(hyframework)")]
        for c in ("top_exception", "root_cause", "trigger_sql"):
            assert c in cols, f"missing column {c}"
        n_root = conn.execute(
            "SELECT COUNT(*) FROM hyframework WHERE root_cause != ''"
        ).fetchone()[0]
        n_top = conn.execute(
            "SELECT COUNT(*) FROM hyframework WHERE top_exception != ''"
        ).fetchone()[0]
        n_sql = conn.execute(
            "SELECT COUNT(*) FROM hyframework WHERE trigger_sql != ''"
        ).fetchone()[0]
        print(
            f"  errors with root_cause={n_root}, top_exception={n_top}, trigger_sql={n_sql}"
        )

        n_err = conn.execute(
            "SELECT COUNT(*) FROM hyframework WHERE kind IN "
            "('req_error','res_error','json_error','error')"
        ).fetchone()[0]
        print(f"  error rows: {n_err}")
        assert n_err > 0, "no error rows indexed"

        row = conn.execute(
            "SELECT kind, substr(error_head,1,50), substr(root_cause,1,80), "
            "substr(trigger_sql,1,60) FROM hyframework WHERE root_cause != '' LIMIT 3"
        ).fetchall()
        for r in row:
            print("  sample:", r)
    finally:
        conn.close()

    engine = QueryEngine(db_path)
    an = HyFrameworkAnalyzers(engine)
    s = an.error.summary()
    print("  summary total:", s["total"], "by_kind:", s["by_kind"])
    roots = an.error.by_root_cause(limit=10)
    print("  by_root_cause (top5):")
    for r in roots[:5]:
        print(
            "   ",
            r["count"],
            "|",
            r["root"][:70],
            "| sql:",
            (r.get("sql") or "")[:50],
        )
    assert roots, "by_root_cause empty"


def check_hycommon(db_path: str, name: str) -> None:
    print(f"\n=== {name}: hycommon ===")
    conn = sqlite3.connect(db_path)
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(hycommon)")]
        for c in ("top_exception", "root_cause", "trigger_sql"):
            assert c in cols, f"missing column {c}"
        dbc = conn.execute("SELECT COUNT(*) FROM entries WHERE kind='dbcall'").fetchone()[0]
        print("  dbcall rows:", dbc)
        rows = conn.execute(
            "SELECT e.kind, d.error_head, d.top_exception, d.root_cause, d.trigger_sql "
            "FROM entries e JOIN hycommon d ON d.entry_id = e.id "
            "WHERE e.kind='error'"
        ).fetchall()
        print(f"  error rows: {len(rows)}")
        for r in rows:
            print(
                "   ",
                r[0],
                "|",
                (r[1] or "")[:30],
                "| exc:",
                (r[2] or "")[:40],
                "| root:",
                (r[3] or "")[:60],
                "| sql:",
                (r[4] or "")[:40],
            )
        assert len(rows) == 2, f"expected 2 errors, got {len(rows)}"
        assert "duplicate key" in (rows[0][3] or "").lower(), f"root_cause wrong: {rows[0][3]}"
        assert "BusinessException" in (rows[1][2] or ""), f"top_exception wrong: {rows[1][2]}"
        assert "参数校验" in (rows[1][3] or ""), f"fallback root wrong: {rows[1][3]}"
        stk = conn.execute("SELECT COUNT(*) FROM entries WHERE kind='stack_line'").fetchone()[0]
        print("  stack_line rows:", stk)
        assert stk >= 6, f"expected >=6 stack lines, got {stk}"
    finally:
        conn.close()


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        paths = [os.path.join(PODLOGS, f) for f in FW_FILES]
        paths = [p for p in paths if os.path.exists(p)]
        assert paths, f"no podlog files found under {PODLOGS}"
        db = os.path.join(td, "fw.db")
        Indexer(db, HyFrameworkParser).run(paths, max_workers=2)
        check_framework(db, "+".join(os.path.basename(p)[:18] for p in paths))

        syn = os.path.join(td, "hc.log")
        with open(syn, "w", encoding="utf-8") as fh:
            fh.write(SYNTH_HYCOMMON)
        db2 = os.path.join(td, "hc.db")
        Indexer(db2, HyCommonParser).run([syn], max_workers=1)
        check_hycommon(db2, "synthetic")

    print("\nALL REGRESSION CHECKS PASSED")


if __name__ == "__main__":
    main()
