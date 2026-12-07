# 宅界 · 住宅加梯意见回执复核

溪港楼栋议事组有两名资格复核员、三名走访员和轮值观察员。走访员原来用楼层清单手写住户回执，授权替换时在另一张表改日期，月底再手工统计。商铺可能被串入分母，被替换授权的旧回执可能重复计算，各楼层补访优先级缺少可复核依据。宅界把房号资格、委托事件、实际回执和匿名冻结关联起来。回执门槛由本次演练配置，数据和结果均用于模拟协商。

## 启动与权限

```bash
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://localhost:18607/health
``

网关 18607、FastAPI 19607、PostgreSQL 18107。API 说明在 `/openapi.json`。五个服务为网关、Python FastAPI、统计 worker、PostgreSQL 与 Redis。业务代码在 `backend/domain/`，数据约束在 `backend/migrations/`。本地可安装后端 requirements，配置 `DATABASE_URL`、`REDIS_URL`、`PROJECT_ID`、`JWT_SECRET`，分别运行 `uvicorn main:app` 与 `python -m core.queue_worker`。播种提供六号楼演练、两套可核回执的住宅、一间商铺和 12 个历史分层汇总。登录后使用 JWT Bearer。MIT License。

| 账号 / 密码 | 工作 |
|---|---|
| `admin / admin-wangxu-demo` | 开立演练、确认资格、见证委托更替、冻结汇总 |
| `operator / operator-wangxu-demo` | 录入房号和当前回执，运行分层完整度估算 |
| `viewer / viewer-wangxu-demo` | 读取匿名汇总和后台模型，不读逐户名册或授权编号 |

## 当班演练

1. 09:00 开立六号楼 `HARBOR-06`，确认内部回执门槛为已核住宅的 75%。
2. 09:10 比对 `6号楼资格清点.csv`，确认两户住宅和一间商铺。
3. 09:20 收录 201 户直接回执，核对 601 户第一份代理授权与回执。
4. 09:40 替换 601 户代理授权。旧回执退出现行统计，已保存的估算标为过时。
5. 10:00 用当前修订运行分层 Beta–Binomial，查看楼层补访建议。仅一户有效的状态拒绝冻结。
6. 10:30 收取第二份授权对应的新回执，重新计算同一楼栋。
7. 11:00 主管冻结当前统计，观察员对照支持、反对、弃权和确认总数。
8. 11:15 检查冻结后不能再写回执或修改资格。

参照相邻旧楼栋的住宅回执数，用连续性校正比例估计全局均值，借二项采样方差校正后的组间方差学习 Beta 先验强度。楼层带以历史分组均值向全局均值部分收缩。当前已确认与未确认数更新 Alpha/Beta；固定种子抽样近似 90% 可信区间。估算记录绑定账目修订及历史摘要。冻结只依据真实有效回执与配置门槛，输出刊发编号和总数。用途、意见类型和楼层分组分别定义于 `roster.py`、`receipts.py`、`counting.py` 和对应迁移。

## 目录结构

```text
├── backend/                  FastAPI 应用、业务处理和后台任务
│   ├── main.py               应用入口，注册 API 路由并在启动时执行数据库迁移
│   ├── Dockerfile            构建 API 和 worker 共用的 Python 镜像
│   ├── requirements.txt      Python 依赖清单
│   ├── core/                 运行配置、权限、数据库、审计与任务队列
│   │   ├── config.py         读取数据库、Redis 和应用运行配置
│   │   ├── auth_routes.py    登录和身份查询接口
│   │   ├── jobs.py           后台任务入队与状态查询
│   │   └── queue_worker.py   从 PostgreSQL 取任务，执行后记录结果并更新 Redis 心跳
│   ├── domain/               住户资格、授权替换、走访回执、补访估计与匿名冻结
│   │   ├── routes.py         业务 API 的路由入口
│   │   ├── proxies.py        处理住户委托授权和替换
│   │   ├── counting.py       汇总符合资格且有效的回执
│   │   ├── beta_binomial.py  估计各组的历史回复概率
│   │   ├── statements.py     冻结匿名版走访结果
│   │   ├── tasks.py          为 worker 注册本项目的异步任务
│   │   └── seed.py           准备业务演示数据
│   ├── migrations/           按编号执行的 PostgreSQL 迁移，覆盖房号清册、委托回执、响应历史和匿名冻结
│   │   └── 001_core.sql      创建账号、审计事件和任务队列表
│   └── scripts/              演示环境初始化命令
│       └── seed_demo.py      初始化演示账号并导入业务样例
├── gateway/                  Nginx 网关配置
│   └── default.conf          转发 HTTP 请求到 API，并限制登录频率
├── .env.example              本地启动所需的环境变量示例
└── docker-compose.yml        编排网关、API、worker、PostgreSQL 与 Redis
```
