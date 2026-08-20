"""回归验证: HyFramework 浓缩错误块模型 + 各维度聚合。

用合成 hyframework 日志(覆盖 res_error / req_error / JSON错误 / 普通错误、
Caused by 链、SQL、数据库权限/表不存在、WARN 噪音)走真实 Indexer, 断言:
  * WARN/INFO/DEBUG 噪音被丢弃(entries 里只有 ERROR 错误头)
  * 框架帧被过滤, 只保留公司包帧(过滤器链/持久层也被丢)
  * 异常链去重正确、根因归一化、触发 SQL 提取、DB 错误分类
  * 多文件并行合并后 block/frame 表正确
  * 分析器各聚合维度(种类/接口/SQL/数据库/Java文件)可下钻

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
from src.analysis.hyframework.framework_error import FrameworkErrorAnalyzer

FAIL = []


def check(name: str, cond: bool, detail: str = "") -> None:
    mark = "PASS" if cond else "FAIL"
    print(f"[{mark}] {name}{(' — ' + detail) if detail and not cond else ''}")
    if not cond:
        FAIL.append(name)


# ----------------------------------------------------------------------
# 合成日志
# ----------------------------------------------------------------------

SYNTH = """\
2026-08-20 09:30:00.001 [http-nio-8180-exec-1] WARN  hy.framework - 没有配置指定的应用参数：showServerName，将使用默认的配置
2026-08-20 09:30:00.002 [http-nio-8180-exec-1] DEBUG hy.framework - 调用远程服务:,服务应用:gbc-xxx,耗时:2
2026-08-20 09:30:01.123 [http-nio-8180-exec-2] ERROR hy.framework - AES解密失败！
java.lang.RuntimeException: AES解密失败！
\tat com.haiyisoft.cloud.core.crypto.symmetric.AESUtil.decrypt(AESUtil.java:108)
\tat com.haiyisoft.cloud.core.util.EncryptUtil.decryptByAES(EncryptUtil.java:181)
\tat com.haiyisoft.cloud.web.right.controller.PersonSelectController.sanitizePersonList(PersonSelectController.java:70)
\tat com.haiyisoft.cloud.web.right.controller.PersonSelectController.retrieve(PersonSelectController.java:43)
\tat com.haiyisoft.cloud.web.filter.AuthenticationFilter.doFilter(AuthenticationFilter.java:357)
\tat org.springframework.web.servlet.DispatcherServlet.doDispatch(DispatcherServlet.java:1089)
\tat java.base/jdk.internal.reflect.NativeMethodAccessorImpl.invoke0(Native Method)
Caused by: java.lang.NumberFormatException: For input string: "~" under radix 16
\tat java.base/java.lang.Integer.parseInt(Integer.java:668)
\tat com.haiyisoft.cloud.core.crypto.symmetric.AESUtil.fromHexString(AESUtil.java:162)
\tat com.haiyisoft.cloud.core.crypto.symmetric.AESUtil.decrypt(AESUtil.java:102)
\t... 90 common frames omitted
2026-08-20 09:31:00.456 [http-nio-8180-exec-3] ERROR hy.framework - 资源请求【http://172.19.140.190:9010/gbc-pssc-syssupport-service/fservice/sysparam/paramtype/update】出错，错误详情：could not execute statement [[10.244.20.66:55974/172.19.140.3:8000] ERROR: The operation permission on relation ep_sys_extend_property is denied.   ???N/A.] [insert into ep_sys_extend_property (ext_name) values (?)]; SQL [insert into ep_sys_extend_property (ext_name) values (?)]
com.haiyisoft.cloud.mservice.exception.RestServiceException: could not execute statement [[10.244.20.66:55974/172.19.140.3:8000] ERROR: The operation permission on relation ep_sys_extend_property is denied.   ???N/A.] [insert into ep_sys_extend_property (ext_name) values (?)]
\tat com.haiyisoft.cloud.mservice.restful.call.RestfulTemplate.doExecute(RestfulTemplate.java:251)
\tat com.haiyisoft.cloud.service.split.SplitSystemParamService.updateParamTypes(SplitSystemParamService.java:82)
\tat com.haiyisoft.cloud.web.ui.spring.frameapp.ParamTypeMaintainController.update(ParamTypeMaintainController.java:62)
\tat com.haiyisoft.cloud.persist.tenant.aspect.DataSourceAspect.around(DataSourceAspect.java:59)
\tat org.springframework.web.servlet.DispatcherServlet.doDispatch(DispatcherServlet.java:1089)
Caused by: java.lang.Throwable: could not execute statement [[10.244.20.66:55974/172.19.140.3:8000] ERROR: The operation permission on relation ep_sys_extend_property is denied.   ???N/A.]
Caused by: java.lang.Throwable: ERROR: The operation permission on relation ep_sys_extend_property is denied.
Caused by: java.lang.Throwable: The operation permission on relation ep_sys_extend_property is denied
2026-08-20 09:32:00.789 [http-nio-8180-exec-4] ERROR hy.framework - {"id":null,"resCode":-1,"serviceUrl":"/gbc-pssc-workflow-service/workOrderCommon/queryWorkOrderForJump","errMsg":"您好,未查询到工作单跳转信息!","errStack":"com.haiyisoft.cloud.mservice.exception.RestServiceException: 您好,未查询到工作单跳转信息!\\n\\tat com.csg.workflow.workordermanage.service.impl.WorkOrderCommonServiceImpl.queryWorkOrderForJump(WorkOrderCommonServiceImpl.java:114)\\n\\tat com.csg.workflow.workordermanage.controller.WorkOrderCommonController.queryWorkOrderForJump(WorkOrderCommonController.java:37)\\n\\tat java.base/jdk.internal.reflect.NativeMethodAccessorImpl.invoke0(Native Method)\\n","chainId":"bf31cee2-3b65-46e8-ac0c-4641bb5e6b8d"}
2026-08-20 09:33:00.111 [http-nio-8180-exec-5] ERROR hy.framework - 请求[/mk-ams-common/workflowcenter/fwyjwzscbsp.do]出错，errCode=-1，errMsg=Method parameter 'id' is required
com.haiyisoft.cloud.mservice.exception.RestServiceException: Method parameter 'id' is required
\tat com.haiyisoft.cloud.mservice.restful.call.RestfulTemplate.doExecute(RestfulTemplate.java:251)
\tat com.csg.common.ui.workorder.controller.WorkOrderCommonController.queryWorkOrderForJump(WorkOrderCommonController.java:57)
\tat org.springframework.web.servlet.DispatcherServlet.doDispatch(DispatcherServlet.java:1089)
2026-08-20 09:34:00.222 [http-nio-8180-exec-6] ERROR hy.framework - 请求[/mk-ams-common/dform/webflow/init]出错，errCode=-1，errMsg=could not execute statement
com.haiyisoft.cloud.mservice.exception.RestServiceException: could not execute statement [[172.19.140.3:8000] ERROR: relation "ep_flow_definition" does not exist]
\tat com.haiyisoft.cloud.mservice.restful.call.RestfulTemplate.doExecute(RestfulTemplate.java:251)
\tat com.csg.common.ui.workorder.service.impl.WorkOrderCommonServiceImpl.queryWorkOrderForJump(WorkOrderCommonServiceImpl.java:21)
Caused by: java.sql.SQLGrammarException: could not execute statement [[172.19.140.3:8000] ERROR: relation "ep_flow_definition" does not exist]
\tat com.haiyisoft.cloud.mservice.restful.call.RestfulTemplate.doExecute(RestfulTemplate.java:251)
"""


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="block_verify_")
    files = [
        os.path.join(tmp, "gbc-app-a_hyframework2026-08-20.0.log"),
        os.path.join(tmp, "gbc-app-b_hyframework2026-08-20.0.log"),
    ]
    for p in files:
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(SYNTH)

    db = os.path.join(tmp, "index.db")
    res = Indexer(db, HyFrameworkParser).run(files, max_workers=2)
    check("两个文件都解析完成", res.files == files and len(res.files) == 2,
          f"files={res.files}")
    check("产出错误块 = 5/文件 × 2", res.errors == 10, f"errors={res.errors}")

    conn = sqlite3.connect(db)
    check("entries 里只有 ERROR 头行(WARN/DEBUG 已丢)", conn.execute(
        "SELECT COUNT(*) FROM entries WHERE level != 'ERROR'").fetchone()[0] == 0)
    check("entries 行数 = 错误头行数", conn.execute(
        "SELECT COUNT(*) FROM entries").fetchone()[0] == 10)
    check("block 表 10 条", conn.execute(
        "SELECT COUNT(*) FROM framework_error_blocks").fetchone()[0] == 10)
    check("frame 表 > 0", conn.execute(
        "SELECT COUNT(*) FROM framework_error_frames").fetchone()[0] > 0)
    conn.close()

    an = FrameworkErrorAnalyzer(QueryEngine(db))

    # ---- AES 块 ----
    aes = [d for d in an.details(limit=1000) if d["exc_chain"] == "RuntimeException → NumberFormatException"]
    check("AES 异常链", len(aes) == 2, f"n={len(aes)}")
    d = an.block_detail(aes[0]["id"])
    check("AES 公司帧 6 条(过滤器链已丢)", d["frame_count"] == 6, f"frames={[f['file'] for f in d['frames']]}")
    chain = d["display_chain"] if "display_chain" in d else None
    if chain is None:
        # 从 frames + top_frame_count 重建入口→根因链
        top = d["frames"][: d["top_frame_count"]]
        caused = d["frames"][d["top_frame_count"]:]
        chain = list(reversed(top)) + caused
    methods = [f["method"] for f in chain]
    check("AES 调用链: 入口→根因", methods == [
        "retrieve", "sanitizePersonList", "decryptByAES", "decrypt", "fromHexString", "decrypt"], str(methods))
    check("AES 入口 = Controller.retrieve", d["entry_point"].startswith("PersonSelectController.retrieve"),
          d["entry_point"])
    check("AES 根因含 NumberFormat", "NumberFormat" in d["root_cause_raw"])
    check("AES 根因归一化占位符", "For input string: " in d["root_cause_kind"] and "~" not in d["root_cause_kind"])

    # ---- 权限不足块 ----
    perm = [d for d in an.details(limit=1000) if d["db_err_type"] == "权限不足"]
    check("权限不足 2 条", len(perm) == 2, f"n={len(perm)}")
    d = an.block_detail(perm[0]["id"])
    check("权限块 service", d["service"] == "gbc-pssc-syssupport-service", d["service"])
    check("权限块 DB 表", d["db_table"] == "ep_sys_extend_property", d["db_table"])
    check("权限块 SQL 提取", "insert into ep_sys_extend_property" in d["trigger_sql_raw"],
          d["trigger_sql_raw"][:80])
    check("权限块异常链去重", d["exc_chain"] == "RestServiceException → Throwable", d["exc_chain"])
    check("权限块持久层帧已丢", not any(f["cls"].startswith("com.haiyisoft.cloud.persist.") for f in d["frames"]))

    # ---- JSON 块 ----
    js = [d for d in an.details(limit=1000) if d["url_norm"].startswith("/gbc-pssc-workflow-service")]
    check("JSON 块 2 条(serviceUrl 解析)", len(js) == 2, f"n={len(js)}")
    d = an.block_detail(js[0]["id"])
    check("JSON 块含 com.csg 帧", any(f["cls"].startswith("com.csg.") for f in d["frames"]))
    check("JSON 块 service", d["service"] == "gbc-pssc-workflow-service", d["service"])

    # ---- 对象不存在块 ----
    obj = [d for d in an.details(limit=1000) if d["db_err_type"] == "对象不存在"]
    check("表不存在 2 条", len(obj) == 2, f"n={len(obj)}")
    d = an.block_detail(obj[0]["id"])
    check("表不存在 db_table", d["db_table"] == "ep_flow_definition", d["db_table"])

    # ---- 聚合 ----
    kinds = an.by_kind(limit=50)
    check("种类聚合非空", len(kinds) > 0 and sum(k["count"] for k in kinds) == 10,
          f"kinds={[(k['exc_chain'], k['count']) for k in kinds]}")
    sql_agg = an.by_sql(limit=50)
    check("SQL 聚合包含权限 SQL", any("insert into ep_sys_extend_property" in s["sql"] for s in sql_agg))
    url_agg = an.by_interface(limit=50)
    check("接口聚合含 workflow", any("queryWorkOrderForJump" in u["url"] for u in url_agg))
    file_agg = an.by_java_file(limit=50)
    check("Java文件聚合含 WorkOrderCommonServiceImpl",
          any("WorkOrderCommonServiceImpl" in f["file"] for f in file_agg))
    db_agg = an.by_db(limit=50)
    db_types = {d["db_err_type"] for d in db_agg}
    check("数据库分类: 权限不足/对象不存在",
          {"权限不足", "对象不存在"} <= db_types, str(db_types))

    # ---- 下钻 ----
    k = kinds[0]
    sub = an.details_for_kind(k["exc_chain"], k["root"], limit=50)
    check("种类下钻条数一致", len(sub) == k["count"], f"{len(sub)} vs {k['count']}")
    u = next(u for u in url_agg if "queryWorkOrderForJump" in u["url"])
    sub = an.details_for_url(u["url"])
    check("URL 下钻", len(sub) >= 1)
    f0 = file_agg[0]
    sub = an.details_for_file(f0["file"])
    check("文件下钻", len(sub) >= 1)

    # ---- 清理 ----
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)

    print()
    if FAIL:
        print(f"{len(FAIL)} 项失败: {FAIL}")
        return 1
    print("全部通过 ✅")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
