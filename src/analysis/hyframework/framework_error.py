"""HyFramework 错误分析器 —— 浓缩错误块模型。

解析期已把错误「过滤 + 归一化 + 分类」成 ``framework_error_blocks`` /
``framework_error_frames`` 表, 这里只需 GROUP BY 即可得到各维度聚合:

  * 错误种类: ``exc_chain`` + 归一化根因 ``root_cause_kind``
  * 接口:     归一化 URL ``url_norm``
  * 触发 SQL: 归一化 SQL ``trigger_sql_norm``
  * 数据库错误: 按性质 ``db_err_type``
  * 涉及 Java 文件: frames 表按文件计错误块数

每个聚合项都能下钻到该组的具体错误块(details_*), 再取单块的完整
公司调用链与 Caused by(block_detail)。
"""
from __future__ import annotations

import json
from typing import Any, Optional

from ...storage.query_engine import Filters
from ...utils.exc_chain import clean_noise  # noqa: F401  (兼容旧导入)


class FrameworkErrorAnalyzer:
    def __init__(self, engine):
        self._engine = engine
        self._file_ids: list[int] | None = None

    def set_scope(self, file_ids: list[int] | None) -> None:
        self._file_ids = file_ids

    # ------------------------------------------------------------------
    # 过滤

    def _scope(self, filters: Filters | None) -> Filters:
        f = filters or Filters()
        return Filters(
            file_ids=self._file_ids,
            time_start_epoch=f.time_start_epoch,
            time_end_epoch=f.time_end_epoch,
            keyword=f.keyword,
        )

    def _where(self, f: Filters) -> tuple[str, list[Any]]:
        """WHERE 子句(带 ``b.`` 前缀), 作用于 framework_error_blocks。"""
        clauses: list[str] = []
        params: list[Any] = []
        if f.file_ids:
            clauses.append("b.file_id IN (" + ",".join("?" * len(f.file_ids)) + ")")
            params.extend(f.file_ids)
        if f.time_start_epoch is not None:
            clauses.append("b.ts_epoch >= ?")
            params.append(f.time_start_epoch)
        if f.time_end_epoch is not None:
            clauses.append("b.ts_epoch < ?")
            params.append(f.time_end_epoch)
        if f.keyword:
            clauses.append(
                "(b.error_head LIKE ? OR b.root_cause_raw LIKE ? OR b.url_norm LIKE ?)"
            )
            params += [f"%{f.keyword}%"] * 3
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        return where, params

    def _where_plus(self, f: Filters, extra: str) -> tuple[str, list[Any]]:
        where, params = self._where(f)
        if where:
            return f"{where} AND {extra}", params
        return f" WHERE {extra}", params

    # ------------------------------------------------------------------
    # 汇总

    def summary(self, filters: Filters | None = None) -> dict[str, Any]:
        f = self._scope(filters)
        where, params = self._where(f)

        def _count(extra: str = "") -> int:
            w = where
            if extra:
                w = f"{where} AND {extra}" if where else f" WHERE {extra}"
            with self._engine._conn() as c:
                return c.execute(
                    f"SELECT COUNT(*) FROM framework_error_blocks b{w}", params
                ).fetchone()[0]

        with self._engine._conn() as c:
            services = c.execute(
                "SELECT COUNT(DISTINCT b.deployment) FROM framework_error_blocks b"
                f"{where + ' AND b.deployment != ' if where else ' WHERE b.deployment != '}"
                "''",
                params,
            ).fetchone()[0]
            files = c.execute(
                "SELECT COUNT(DISTINCT f.file) FROM framework_error_frames f "
                f"JOIN framework_error_blocks b ON b.id = f.block_id{where}",
                params,
            ).fetchone()[0]
        return {
            "total": _count(),
            "services": services,
            "java_files": files,
            "db_errors": _count("b.db_err_type != ''"),
        }

    # ------------------------------------------------------------------
    # 错误种类(核心)

    def by_kind(self, filters: Filters | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """按 (异常链, 归一化根因) 聚合错误种类, 每类带一条代表样本。"""
        f = self._scope(filters)
        where, params = self._where(f)
        sql = (
            f"SELECT b.exc_chain, b.root_cause_kind, COUNT(*) n "
            f"FROM framework_error_blocks b{where} "
            "GROUP BY b.exc_chain, b.root_cause_kind ORDER BY n DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            rows = [dict(r) for r in c.execute(sql, params + [limit])]
        out = []
        for r in rows:
            samp = self._sample(r["exc_chain"], r["root_cause_kind"], f)
            out.append(
                {
                    "exc_chain": r["exc_chain"],
                    "root": r["root_cause_kind"],
                    "count": r["n"],
                    "sample_ts": samp.get("ts", ""),
                    "sample_url": samp.get("url_norm", ""),
                    "entry_point": samp.get("entry_point", ""),
                    "service": samp.get("service", ""),
                    "deployment": samp.get("deployment", ""),
                    "error_head": samp.get("error_head", ""),
                }
            )
        return out

    def _sample(self, exc_chain: str, root_kind: str, f: Filters) -> dict:
        where, params = self._where_plus(
            f, "b.exc_chain=? AND b.root_cause_kind=?"
        )
        with self._engine._conn() as c:
            row = c.execute(
                f"SELECT ts, url_norm, entry_point, service, deployment, error_head "
                f"FROM framework_error_blocks b{where} "
                "ORDER BY b.ts_epoch DESC LIMIT 1",
                params + [exc_chain, root_kind],
            ).fetchone()
        return dict(row) if row else {}

    # ------------------------------------------------------------------
    # 其它维度聚合

    def by_interface(self, filters: Filters | None = None, limit: int = 30) -> list[dict[str, Any]]:
        f = self._scope(filters)
        where, params = self._where_plus(f, "b.url_norm != ''")
        sql = (
            f"SELECT b.url_norm url, b.service, COUNT(*) n, "
            f"COUNT(DISTINCT b.entry_point) methods "
            f"FROM framework_error_blocks b{where} "
            "GROUP BY b.url_norm, b.service ORDER BY n DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    def by_sql(self, filters: Filters | None = None, limit: int = 30) -> list[dict[str, Any]]:
        f = self._scope(filters)
        where, params = self._where_plus(f, "b.trigger_sql_norm != ''")
        sql = (
            f"SELECT b.trigger_sql_norm sql, b.trigger_sql_raw sample, "
            f"COUNT(*) n, COUNT(DISTINCT b.entry_point) methods "
            f"FROM framework_error_blocks b{where} "
            "GROUP BY b.trigger_sql_norm ORDER BY n DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    def by_db(self, filters: Filters | None = None, limit: int = 20) -> list[dict[str, Any]]:
        f = self._scope(filters)
        where, params = self._where_plus(f, "b.db_err_type != ''")
        sql = (
            f"SELECT b.db_err_type, COUNT(*) n, MAX(b.db_table) db_table, "
            f"COUNT(DISTINCT b.entry_point) methods "
            f"FROM framework_error_blocks b{where} "
            "GROUP BY b.db_err_type ORDER BY n DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    def by_java_file(self, filters: Filters | None = None, limit: int = 30) -> list[dict[str, Any]]:
        """按公司 Java 文件聚合: 出错的错误块数 + 涉及方法数。"""
        f = self._scope(filters)
        where, params = self._where(f)
        sql = (
            f"SELECT f.file, COUNT(DISTINCT f.block_id) n, "
            f"COUNT(DISTINCT f.method) methods, COUNT(*) occurrences "
            f"FROM framework_error_frames f "
            f"JOIN framework_error_blocks b ON b.id = f.block_id{where} "
            "GROUP BY f.file ORDER BY n DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    # ------------------------------------------------------------------
    # 明细下钻

    def details(
        self,
        filters: Filters | None = None,
        limit: int = 200,
        extra: str = "",
        extra_params: tuple = (),
    ) -> list[dict[str, Any]]:
        f = self._scope(filters)
        where, params = self._where(f)
        if extra:
            where, params = self._where_plus(f, extra)
        sql = (
            f"SELECT b.id, b.ts, b.thread, b.service, b.deployment, b.url_norm, "
            f"b.error_head, "
            f"b.exc_chain, b.root_cause_raw, b.trigger_sql_raw, b.entry_point, "
            f"b.db_err_type, b.db_table, b.frame_count "
            f"FROM framework_error_blocks b{where} "
            "ORDER BY b.ts_epoch DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            return [dict(r) for r in c.execute(sql, params + list(extra_params) + [limit])]

    def details_for_kind(self, exc_chain: str, root_kind: str, filters=None, limit: int = 200) -> list[dict[str, Any]]:
        return self.details(
            filters, limit,
            extra="b.exc_chain=? AND b.root_cause_kind=?",
            extra_params=(exc_chain, root_kind),
        )

    def details_for_url(self, url: str, filters=None, limit: int = 200) -> list[dict[str, Any]]:
        return self.details(filters, limit, extra="b.url_norm=?", extra_params=(url,))

    def details_for_sql(self, sql: str, filters=None, limit: int = 200) -> list[dict[str, Any]]:
        return self.details(filters, limit, extra="b.trigger_sql_norm=?", extra_params=(sql,))

    def details_for_db(self, db_type: str, filters=None, limit: int = 200) -> list[dict[str, Any]]:
        return self.details(filters, limit, extra="b.db_err_type=?", extra_params=(db_type,))

    def details_for_file(self, file: str, filters=None, limit: int = 200) -> list[dict[str, Any]]:
        return self.details(
            filters, limit,
            extra=(
                "EXISTS (SELECT 1 FROM framework_error_frames f "
                "WHERE f.block_id = b.id AND f.file = ?)"
            ),
            extra_params=(file,),
        )

    def block_detail(self, block_id: int) -> dict[str, Any] | None:
        """单块完整详情: 头字段 + 公司调用链 + 各层 Caused by。"""
        with self._engine._conn() as c:
            row = c.execute(
                "SELECT * FROM framework_error_blocks WHERE id = ?", (block_id,)
            ).fetchone()
            if row is None:
                return None
            frames = [
                dict(r)
                for r in c.execute(
                    "SELECT seq, cls, method, file, line FROM framework_error_frames "
                    "WHERE block_id = ? ORDER BY seq",
                    (block_id,),
                )
            ]
        d = dict(row)
        d["frames"] = frames
        try:
            d["caused_by"] = json.loads(d.get("caused_by") or "[]")
        except Exception:
            d["caused_by"] = []
        return d
