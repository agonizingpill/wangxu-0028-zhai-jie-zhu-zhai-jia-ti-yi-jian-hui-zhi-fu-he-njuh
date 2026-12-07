# 宅界 · 住宅加梯意见回执复核

溪港楼栋议事组有两名资格复核员、三名走访员和轮值观察员。走访员原来用楼层清单手写住户回执，授权替换时在另一张表改日期，月底再手工统计。商铺可能被串入分母，被替换授权的旧回执可能重复计算，各楼层补访优先级缺少可复核依据。宅界把房号资格、委托事件、实际回执和匿名冻结关联起来。回执门槛由本次演练配置，数据和结果均用于模拟协商。

## 启动与权限

```bash
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://localhost:18607/health
``

网关 18607、FastAPI 19607、PostgreSQL 18107。API 说明在 `/openapi.json`。五个服务为网关、Python FastAPI、统计 worker、PostgreSQL 与 Redis。业务代码在 `backend/domain/`，数据约束在 `backend/migrations/`。本地可安装后端 requirements，配置 `DATABASE_URL`、`REDIS_URL`、`PROJECT_ID`、`JWT_SECRET`，分别运行 `uvicorn main:app` 与 `python -m core.queue_worker`。播种提供六号楼演练、两套可核回执的住宅、一间商铺、12 个历史分层汇总和 16 条往批复核签认/翻案记录。登录后使用 JWT Bearer。MIT License。

| 账号 / 密码 | 工作 |
|---|---|
| `admin / admin-wangxu-demo` | 开立演练、确认资格、见证委托更替、冻结汇总 |
| `operator / operator-wangxu-demo` | 录入房号和当前回执，运行分层完整度估算 |
| `reviewer1 / reviewer1-wangxu-demo` | 资格复核员：查翻案风险、采信回执、按户追溯依据 |
| `reviewer2 / reviewer2-wangxu-demo` | 第二名复核员，与 reviewer1 并发提交时只留一份决定 |
| `viewer / viewer-wangxu-demo` | 读取匿名汇总和后台模型，不读逐户名册或授权编号 |

## 回执复核与一份有效意见

公示前同一户可能同时持有入户登记回执和亲属代交回执，两份都有签字、意见相反。登记台**两份都收下**，逐户复核后才确定唯一有效意见：

1. 回执按 `entry_kind` 区分 `direct`（入户）与 `proxy`（代交）。代交回执必须引用当前未撤销的委托授权，并记录代交人；同一户可并存多份回执，互不覆盖。
2. 每登记一份新证据，该户复核槽位置回 `pending`。待核户不计支持、反对，也不计弃权，只在 `pending` 户数里出现。
3. 复核员先看 `/review-risk`：往批复核记录按入户/代交分层，用连续性校正比例和 Beta–二项模型估计翻案后验；最近批次代交翻案更频繁会体现为更高的近期翻案率。新来的代交人没有历史记录时返回 `submitter_track_record=false`，只给类别先验，不混入他人数据。
4. 复核提交带 `request_ref`：同一请求重试返回同一条台账且不重复计数（幂等）；两名复核员同时提交同一户时，行锁与唯一槽位保证只有一份决定落账，后者收到 409。
5. 户主后来改主意补交回执会重新打开复核槽位；旧决定保留在追加式台账里并标记 `superseded`，新决定追加而非覆盖。复核员可按户查到采信了哪份回执、签字人、依据说明和当时的翻案风险快照。
6. 只有 `confirmed` 的户进入支持/反对/弃权统计；匿名冻结结果只列户数，不含房号、签字人或授权编号。

### 复核相关接口

| 方法与路径 | 角色 | 用途 |
|---|---|---|
| `POST /review-history` | admin、reviewer | 录入往批签认/翻案案例（按代交人归因） |
| `GET /canvasses/{code}/review-queue` | admin、reviewer、operator | 待核户队列，按回执数排序 |
| `GET /canvasses/{code}/review-progress` | admin、reviewer、operator | 已核/待核户数与累计裁定数 |
| `GET /canvasses/{code}/units/{u}/review-risk` | admin、reviewer、operator | 该户每份回执的翻案风险估计 |
| `POST /canvasses/{code}/units/{u}/reviews` | reviewer、admin | 提交采信决定（`request_ref` 幂等） |
| `GET /canvasses/{code}/units/{u}/reviews` | admin、reviewer、operator | 按户查采信回执、依据与台账历史 |
| `GET /canvasses/{code}/units/{u}/receipts` | admin、reviewer、operator | 该户全部已收回执 |

## 当班演练

1. 09:00 开立六号楼 `HARBOR-06`，确认内部回执门槛为已核住宅的 75%。
2. 09:10 比对 `6号楼资格清点.csv`，确认两户住宅和一间商铺。
3. 09:20 同一户收下入户登记与亲属代交两份签字回执（意见可相反），两户都进入待核队列，暂不计支持或弃权。
4. 09:40 复核员查看逐户翻案风险：代交回执参考往批签认/翻案记录与代交人历史，新代交人标记无历史；据此采信一份回执并写明依据。替换代理授权后，旧授权下的代交回执不再能作为新证据登记。
5. 10:00 用当前修订运行分层 Beta–Binomial，查看楼层补访建议。仍有待核户、确认数不足门槛时拒绝冻结。
6. 10:30 户主改主意补交回执后该户重新待核，复核员重新采信，再重新计算同一楼栋。
7. 11:00 主管冻结当前统计，观察员对照支持、反对、弃权、待核与确认户数；匿名结果只有户数。
8. 11:15 检查冻结后不能再写回执、提交复核或修改资格。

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
│   ├── domain/               住户资格、授权替换、走访回执、翻案风险、复核裁定与匿名冻结
│   │   ├── routes.py         业务 API 的路由入口
│   │   ├── proxies.py        处理住户委托授权和替换，记录代交人
│   │   ├── receipts.py       并存入户与代交回执，新证据重置复核槽位
│   │   ├── review_history.py 往批复核签认/翻案案例
│   │   ├── overturn_risk.py  Beta–二项翻案风险估计（含新代交人标记）
│   │   ├── reviews.py        幂等且并发安全的逐户复核裁定与台账
│   │   ├── counting.py       一份有效意见/户，待核户不进意见统计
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
