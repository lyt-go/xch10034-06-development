# 重大动物疫病防控系统

防疫员、检疫员和兽医主管共同管理养殖场免疫接种和疫情排查，记录抗体检测结果和扑杀处置，核验免疫密度后按防控方案启动应急响应。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/voucher.py   检疫凭证本库位领用批准单接口（/api/voucher/*）
│   ├── app/services/voucher_requisition.py
│   │                              凭证本领用：库位余量、分库扣账、并发与幂等、归还对账
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   ├── app/store.py          内存数据仓库、凭证本专用表与示例数据
│   └── tests/                凭证批准单端到端与并发压力测试
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 养殖场登记 | `farm_register` | 场户档案 | 场户编号、场户名称、所在区域 |
| 疫苗管理 | `vaccine_manage` | 疫苗档案 | 疫苗名称、疫苗类型、生产厂家 |
| 免疫记录 | `immunity_record` | 免疫档案 | 关联场户、畜种、疫苗名称 |
| 抗体检测 | `antibody_test` | 检测报告 | 关联场户、样品编号、检测病种 |
| 疫情报告 | `outbreak_report` | 疫情档案 | 报告来源、疑似病种、发生场户 |
| 扑杀处置 | `cull_disposal` | 处置档案 | 关联疫情、扑杀畜种、扑杀数量 |
| 疫区划定 | `epidemic_zone` | 疫区档案 | 关联疫情、疫点范围、疫区范围 |
| 检疫监督 | `quarantine_check` | 检疫档案 | 检疫对象、检疫畜种、检疫数量 |
| 消毒灭源 | `disinfect_work` | 消毒记录 | 消毒对象、消毒范围、消毒药剂 |
| 流行病学调查 | `monitor_survey` | 流调档案 | 调查病种、调查区域、调查户数 |
| 应急物资 | `emergency_supply` | 物资档案 | 物资名称、物资类型、数量 |
| 人员培训 | `personnel_train` | 培训记录 | 培训主题、培训对象、培训讲师 |
| 实验室认证 | `lab_accredit` | 认证档案 | 实验室名称、认证项目、认证机构 |
| 信息报送 | `data_reporting` | 报送档案 | 报送单位、报送内容、报送时间 |
| 跨境联防 | `cross_border` | 联防档案 | 联防区域、参与单位、联防措施 |
| 扑杀补偿 | `compensation_fund` | 补偿档案 | 关联疫情、补偿对象、扑杀数量 |
| 风险评估 | `risk_assessment` | 评估报告 | 评估对象、评估病种、风险因素 |
| 年度总结 | `annual_summary` | 总结报告 | 总结年份、免疫密度、疫情次数 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 检疫凭证本库位领用批准单

检疫监督页面提供「办公室空白检疫凭证本审核纸本领用」入口（`/voucher-requisition`）。
凭证本按主库 `MAIN`、备用库 `BACKUP` 独立建账，初始各 10 本、每库保留余量 4 本。

- 经办提交领用申请 → 签发仓管审批生成库位领用批准单，批准单只对所列地点和凭证本数有效；
- 审批与出库都校验 `在库 - 保留余量 - 在途占用 ≥ 本数`，主库/备用库分别扣账，
  已批准未签领部分计入在途占用且只计算一次（批准重送、部分签领不重复占用）；
- 出库确认在 `BEGIN IMMEDIATE` 事务内串行执行，两席同时确认不会让任一库跌破保留余量；
- `X-Request-Id`/`request_id` 幂等：同号重放返回首次回执，扫码重试不重复扣账；
- 归还从批准单详情页登记，沿原批准单原库位行对账并记录归还位置；
- 改派只换责任归属，历史打印凭证与已签领/归还台账不作废（有打印凭证时拒绝改派）。

测试（脚本自动为两个套件分别启动专用干净库并在结束后停服）：

```bash
backend/tests/run_voucher_tests.sh
# 也可分别手动运行（服务须用独立 WORKBENCH_DB 启动）：
#   backend/.venv/bin/python -I backend/tests/test_voucher_flow.py http://127.0.0.1:8020
#   backend/.venv/bin/python -I backend/tests/test_voucher_concurrency.py http://127.0.0.1:8020
```
