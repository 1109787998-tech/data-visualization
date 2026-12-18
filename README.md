# AI Commerce Monitor | 电商 AI 实时经营监管系统

> 面向电商经营管理者的 AI 应用概念验证：自动获取业务数据、持续监测经营指标、发现异常并调用大模型辅助分析。

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB) ![FastAPI](https://img.shields.io/badge/FastAPI-HTTP_API-009688) ![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-red) ![Scope](https://img.shields.io/badge/Scope-PoC-blue)

## 01 项目总览

电商管理者需要及时了解经营状态，发现广告投产效率下降、直播成交转化率异常等问题。本项目将业务数据采集、指标计算、异常预警和 AI 分析串成一条自动运行的链路，通过网页集中展示结果。

**项目性质：** 使用模拟电商数据、真实 HTTP 通信及数据库存储的可运行演示。配置模型 API 密钥后可请求真实大模型。尚未接入真实电商平台，未验证生产经营收益。

```mermaid
flowchart LR
    A[模拟电商业务系统] -->|HTTP JSON| B[定时采集]
    B --> C[指标计算与异常判断]
    C --> D[(经营数据与异常记录)]
    C -->|新异常| E[AI 辅助分析]
    E -->|保存分析| D
    D --> F[监管查询 API]
    F --> G[实时经营工作台]
```

### V2 经营数据展示

- `data/business.db`：已提交的30天 × 3平台虚构经营数据（90条），金额为元，含成交额、归因成交额、广告费、访客、订单和退款。首次启动复制到 `data/business-runtime.db`，对齐运行日期；跨天重新初始化演示副本。每个模拟窗口更新当日数据。
- `data/monitor.db`：监管侧默认数据库，由程序自动创建，接收 HTTP API 的每日数据（`daily_snapshots`）和窗口数据（`snapshots`），并保存预警及 AI 分析（`alerts`）。已有 `.env` 可继续使用原数据库路径，自动补齐新列；旧窗口缺少归因数据，不再参与实时趋势。运行文件不提交 Git。
- 看板包含今日累计经营指标、30日成交额趋势、三平台数据表及实时窗口预警。每日累计指标和实时窗口独立展示；模拟异常可在下一轮采集触发，累计指标不会瞬间大幅变化。历史日期是模拟日期，昨日对比为昨日全天。
- 更新已有本地仓库：停止程序，在项目终端执行 `git pull --ff-only`，然后 `uv sync`、`uv run python run.py`。保留原 `.env`；首次安装可复制 `.env.example`。

## 02 工程组织与开发路线

采用模块化 Router / Service / Repository 分层，沿用 What2Eat 的对象组装思路。以下阶段按当前源码的依赖关系安排，是推荐开发与阅读顺序；独立模块可以并行实现，并非历史提交记录。

| 层级 / 模块 | 职责 | 技术 |
| --- | --- | --- |
| 基础设施 | 配置、Engine、Session 工厂 | Pydantic Settings、SQLAlchemy |
| 数据契约 | 输入、输出数据结构与校验 | Pydantic |
| 数据层 | ORM 模型、数据库读写 | SQLAlchemy |
| 业务层 | 指标计算、异常判断、事务协调 | Python |
| 外部接入 | 模拟业务接口、模型调用 | FastAPI、HTTPX |
| 自动化组装 | 周期采集、AI 任务、生命周期 | asyncio、FastAPI lifespan |
| 接口与展示 | 路由、响应、网页 | FastAPI、HTML/CSS/JavaScript |

```mermaid
flowchart TD
    A[01 基础设施与数据契约] --> B[02 数据层]
    B --> C[03 业务层]
    C --> D[04 外部接口接入]
    D --> E[05 自动化流程组装]
    E --> F[06 接口与网页展示]
```

## 03 按代码依赖分阶段实现

### 第一阶段：基础设施与数据契约

**目标：** 先准备后续模块需要的配置、数据库资源及输入输出类型。

| 顺序 | 编写文件 | 工程实现与形成的能力 |
| --- | --- | --- |
| 1 | `src/core/config.py` | 定义 `Settings`（继承 Pydantic Settings 的 `BaseSettings`），读取数据库 URL、业务 API 地址、阈值和模型配置。 |
| 2 | `src/core/db.py` | 定义 `Base`；`create_database(database_url)` 调用 SQLAlchemy 的 `create_engine()` 和 `sessionmaker()`，返回 Engine 与 Session 工厂。 |
| 3 | `src/monitoring/daily.py` → `src/monitoring/schemas.py` | 定义每日数据类型 `DailyMetrics`，以及 `BusinessSnapshot`、`MetricResponse`、`AlertResponse`、`DashboardResponse`，约束业务输入与 API 输出。 |

```mermaid
flowchart LR
    A[Settings 配置类] -->|database_url| B[create_database]
    B --> C[Engine]
    C --> D[Session 工厂]
    E[Pydantic BaseModel] --> F[BusinessSnapshot 等数据模型]
```

**阶段成果：** 后续模块可以创建配置实例、数据库会话，并使用明确的数据类型传递数据。此时还没有实际采集和监管功能。

### 第二阶段：数据层

**前置能力：** 已有 `Base`、Session 工厂和 Schema。

| 顺序 | 编写文件 | 工程实现与形成的能力 |
| --- | --- | --- |
| 1 | `src/monitoring/models.py` | 继承 `Base`，定义 `Snapshot`（经营快照）和 `Alert`（异常事件）ORM 类。 |
| 2 | `src/monitoring/repository.py`、`src/monitoring/daily.py` | 定义每日数据模型与 `DailyRepository`；定义 `MonitoringRepository`，构造时接收 `Session`，封装 `save_snapshot()`、`active_alert()`、`create_alert()`、`update_analysis()`、`history()` 和 `alerts()`。 |

```mermaid
flowchart TD
    A[Session 工厂] -->|创建| B[Session 实例]
    B -->|传入构造函数| C[MonitoringRepository 实例]
    D[Snapshot 与 Alert ORM 类] --> C
    E[MetricResponse 实例] -->|save_snapshot| C
    C -->|Session.add / get / scalars / flush| F[(数据库)]
```

**阶段成果：** 仓储可以创建、查询和更新经营快照及异常事件。`save_snapshot()` 将 ORM 对象加入 Session 并返回是否新增，新增快照与预警由下一阶段统一提交事务；实际建表由第五阶段启动流程完成。

### 第三阶段：业务层

**前置能力：** 已有 `MonitoringRepository`、数据模型及阈值配置。

编写 `src/monitoring/service.py`，定义 `MonitoringService(repository, settings)`。将仓储实例与配置实例传入构造函数，业务方法即可使用数据库操作能力及预警规则。

```mermaid
flowchart TD
    A[BusinessSnapshot 实例] --> B[MonitoringService.ingest]
    C[Repository 与 Settings 实例] --> B
    B --> D[计算指标并创建 MetricResponse]
    D --> E[Repository.save_snapshot]
    E -->|重复数据| J[返回指标与空异常列表]
    E -->|新数据| F[active_alert 查询现有预警]
    F --> G[新建预警 / 保留 / 恢复]
    G --> H[Session.commit]
    H --> I[返回指标与新异常 ID 列表]
```

| 业务指标 | 计算规则 | 演示阈值 |
| --- | --- | --- |
| GMV / 广告费用 | 直接读取当前统计窗口 | 展示 |
| ROAS（广告投产比） | 广告归因成交额 / 广告费用 | 低于 3.0 |
| 成交转化率 | 订单数 / 访客数 | 低于 3% |

**阶段成果：** 输入一个 `BusinessSnapshot`，得到指标结果和新异常列表；持续异常只创建一次，有效指标恢复时关闭预警，分母为零时保持原预警状态。快照与预警在同一事务中保存。

### 第四阶段：外部接口接入

**前置能力：** 已定义业务输入与指标结果类型。以下外部接入模块彼此独立，可以分别开发。

| 顺序 | 编写文件 | 工程实现与形成的能力 |
| --- | --- | --- |
| 1 | `src/mock/seed.py` → `src/mock/main.py` | 生成并复制 SQLite 种子数据；创建独立 FastAPI 应用，`GET /metrics` 生成窗口并更新今日累计数据，`GET /daily-metrics` 查询30日数据，`PUT /scenario/{mode}` 切换场景。 |
| 2 | `src/ai/service.py` | 定义 `AIService(client, settings)`，接收 HTTPX `AsyncClient` 和配置。`analyze(code, threshold, data)` 组装提示词及指标 JSON，通过 HTTP POST 请求模型。 |

```mermaid
flowchart LR
    A[模拟电商服务] -->|GET /metrics| B[业务 JSON]
    C[MetricResponse 与异常阈值] --> D[AIService.analyze]
    D -->|POST /chat/completions| E[大模型 API]
    E --> F[分析状态与内容]
```

**阶段成果：** 具备独立业务数据接口与模型分析能力。AI 输出异常事实、待核实的可能原因及建议；未配置密钥或调用失败时返回明确状态。

### 第五阶段：自动化流程组装

**前置能力：** 数据层、业务层及外部接口均已实现。现在将它们连接起来。

| 顺序 | 编写文件 | 工程实现与形成的能力 |
| --- | --- | --- |
| 1 | `src/monitoring/collector.py` | 定义 `Collector`，传入 `AsyncClient`、Session 工厂、`Settings`，内部创建 `AIService`；通过 `run()` 循环调用 `collect_once()`，先获取每日和实时窗口数据，组装仓储与业务服务，发现新异常后启动模型任务。 |
| 2 | `src/lifespan.py` | 定义 FastAPI 生命周期管理函数，创建 Settings、Engine、Session 工厂、数据表与 HTTP 客户端，实例化 Collector，将共享对象交给 `app.state`，启动后台任务并在关闭时释放资源。 |

**运行时对象组装与调用顺序：**

```mermaid
flowchart TD
    A[lifespan 创建 Settings] --> B[创建 Engine 与 Session 工厂并建表]
    B --> C[创建 AsyncClient 与 Collector]
    C --> D[Collector.run / collect_once]
    D -->|HTTP GET| E[模拟业务 API]
    E -->|JSON| F[BusinessSnapshot.model_validate]
    F --> G[Collector.ingest 创建 Session]
    G --> H[创建 Repository 实例]
    H --> I[传入 MonitoringService]
    I --> J[ingest 保存指标与异常并提交]
    J --> K{存在新异常?}
    K -->|是| L[创建 AI 分析任务]
    L --> M[AIService.analyze]
    M --> N[新 Session 与 Repository 保存分析]
    K -->|否| O[等待下一轮采集]
    L --> O
    O --> D
```

**阶段成果：** 应用启动后可以独立后台运行，每轮采集默认间隔 5 秒。同步数据库操作通过 `asyncio.to_thread()` 执行；AI 分析通过独立任务执行，采集不必等待模型返回。接口异常时保留最后成功的数据并显示失败状态。

### 第六阶段：接口与网页展示

**前置能力：** 后台监管链路已经具备，数据库中可查询经营指标、异常与模型分析。

| 顺序 | 编写文件 | 工程实现与形成的能力 |
| --- | --- | --- |
| 1 | `src/monitoring/router.py` | 创建 `APIRouter`，`GET /api/dashboard` 从 `app.state` 获取共享资源，创建 Session 和 Repository，查询历史与预警，组装 `DashboardResponse`；`PUT /api/demo/scenario/{mode}` 转发场景切换请求。 |
| 2 | `src/main.py` | 创建 FastAPI 应用，绑定 `lifespan`，通过 `include_router()` 注册监管接口，提供首页和健康检查。 |
| 3 | `src/static/index.html` | HTML/CSS/JavaScript 构建看板，每 2 秒请求监管接口，展示数据、趋势、异常状态及 AI 分析。 |
| 4 | `run.py` | 使用 `subprocess` 与 Uvicorn 启动模拟业务 API 和监管应用。 |

```mermaid
flowchart LR
    A[浏览器] -->|GET /api/dashboard| B[Router]
    B --> C[创建 Session 与 Repository]
    C --> D[(查询经营快照和异常)]
    D --> C
    C --> B
    B -->|DashboardResponse JSON| A
```

**阶段成果：** 打开网页即可演示正常经营、异常出现、模型分析和异常恢复。当前查询路由直接使用 Repository，业务规则集中由后台采集调用的 MonitoringService 执行。

## 开发顺序与运行顺序

开发时先定义被依赖的类和函数，再编写调用它们的模块；实际运行时则从 `run.py` 启动应用，通过 `lifespan` 创建并组装对象，再进入后台采集循环。浏览器查询链路与后台监管链路独立运行。

## 04 工程目录

```text
src/
├── core/
│   ├── config.py       # 配置对象
│   └── db.py           # Engine、Session 工厂与 ORM 基类
├── mock/
│   ├── seed.py         # 生成种子数据库并初始化运行副本
│   └── main.py         # 独立模拟业务 API
├── monitoring/
│   ├── daily.py        # 每日数据 Schema、ORM 与 Repository
│   ├── models.py       # ORM 模型
│   ├── schemas.py      # 数据输入与输出模型
│   ├── repository.py   # 数据库操作
│   ├── service.py      # 经营指标与业务规则
│   ├── collector.py    # HTTP 采集与 AI 任务调度
│   └── router.py       # 监管 API
├── ai/service.py       # 模型 API 接入
├── static/index.html   # 经营工作台
├── lifespan.py         # 生命周期管理
└── main.py             # 监管应用入口
data/business.db        # 随仓库提交的虚构种子数据库
run.py                  # 一键启动两个服务
pyproject.toml          # 项目依赖
.env.example            # 配置模板
tests/test_monitor.py  # 基本功能测试
```

对象组装顺序：创建数据库 Session → 传入 Repository → 将 Repository 和配置传入 MonitoringService → 调用业务方法。采集与模型请求使用异步 HTTP；同步数据库操作由采集模块交给线程执行。

## 05 快速运行与作品演示

需要 Python 3.11+（推荐 3.12）与 uv。首次安装依赖需要网络。

```bash
uv sync
# Windows PowerShell: Copy-Item .env.example .env
# macOS/Linux: cp .env.example .env
uv run python run.py
```

- [经营工作台](http://127.0.0.1:8000)
- [监管 API 文档](http://127.0.0.1:8000/docs)
- [模拟业务 API 文档](http://127.0.0.1:8001/docs)

配置 `.env` 后即可启用真实模型：

```dotenv
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4.1-mini
LLM_API_KEY=你的实际密钥
```

支持兼容 Chat Completions 的模型供应商，地址及模型名称按供应商调整。密钥只保存在后端 `.env`，不得提交 GitHub。无密钥时看板与预警仍可运行。

默认 SQLite 自动建表，无需额外安装数据库。如需 PostgreSQL，先启动数据库，执行 `uv sync --extra postgres`，配置 `DATABASE_URL=postgresql+psycopg://用户:密码@localhost:5432/monitor`。

**演示流程：**

1. 点击「正常经营」，等待采集，观察指标和趋势。
2. 点击「经营异常」，等待下一次采集，观察投产比及转化率预警。
3. 已配置模型时，观察新异常对应的 AI 分析结果；持续异常不会重复触发模型调用。
4. 点击「正常经营」，观察异常恢复；历史异常仍可查看。Ctrl+C 停止服务。

## 06 测试与适用边界

```bash
uv run pytest -q
```

基础测试与历史数据测试通过，双服务 HTTP 联调通过。覆盖采集、指标计算、异常触发、去重、恢复、模型 HTTP 协议模拟及监管 API。真实模型供应商调用仍需有效密钥与网络；尚未进行浏览器视觉验收。

- 采集默认每 5 秒执行一次，看板每 2 秒刷新，属于周期采集的近实时演示。正式平台的数据时效、接口权限和频率需单独确认。
- ROAS 使用广告归因成交额除以广告费用；正式业务需明确归因口径。该指标不代表利润。阈值为演示配置，需由企业确认。
- 模型分析提供待核实的原因与建议，人工负责确认及处理。
- 当前仅支持单实例本地演示，暂不包含认证、权限、多租户、任务管理、外部通知等功能。正式落地需获得数据授权并制定安全措施。
