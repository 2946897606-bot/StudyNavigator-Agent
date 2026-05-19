# StudyNavigator

AI 驱动的学习任务操作系统。不是聊天机器人，是基于学习状态感知、任务动态调度与知识库的智能学习策略师。

## 核心功能

- **课表智能导入** -- 支持 Excel 批量导入、自然语言文本解析、截图/照片视觉识别三种方式，豆包视觉模型自动结构化存储
- **作业全生命周期管理** -- 创建、编辑、完成、归档，支持 Excel 和图片导入，自动检测过期项
- **AI 学习计划生成** -- DeepSeek Chat 基于任务优先级、截止日期和课表空闲时间自动生成 7 天计划，严格避让上课时段
- **任务风险分析与排序** -- 自研调度引擎对每项任务进行 0-100 风险评分，按紧急度降序重排，输出 IMMEDIATE/FOCUS/PLAN/MAINTAIN 四级行动建议
- **聊天式任务管理** -- LangGraph Agent 支持自然语言交互，一句话完成创建、完成、删除、修改任务和课表
- **学习策略分析** -- Agent 综合分析近期完成率、科目负载均衡度、效率趋势，输出数据驱动的策略建议
- **多端邮件提醒** -- 支持每日定时推送 HTML 学习计划到邮箱，含课表、分时段任务、即将到期作业和动力语句
- **数据质量检测与修正** -- Agent 自动扫描课表和作业数据异常，视觉识别结果经 LLM 二次校验并自动修正

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | Next.js 15, React 19, TypeScript, Tailwind CSS 4, Radix UI, TanStack Query |
| 后端 | Python 3.12, FastAPI, SQLAlchemy 2.0 (async), Alembic, Pydantic v2 |
| Agent 框架 | LangGraph (StateGraph), LangChain, 17 个工具, 4 节点循环 Agent |
| AI 模型 | DeepSeek Chat（计划生成与对话）, 豆包视觉模型 doubao-seed-2-0-mini |
| 数据库 | PostgreSQL 16, FAISS 向量检索 |
| 定时任务 | APScheduler（Agent 每日唤醒 + 截止检查 + 用户自定义定时） |
| 邮件 | QQ SMTP（HTML 格式每日计划推送 + 截止提醒） |
| 部署 | Docker, Docker Compose |

## 快速开始

### 环境要求

- Docker 20.10+
- Node.js 22+（本地开发）
- Python 3.12+（本地开发）

### 本地启动

```bash
# 1. 克隆项目
git clone <repo-url>
cd StudyPilot

# 2. 配置环境变量
cp backend/.env.example backend/.env
# 编辑 backend/.env，填入以下关键配置：
#   DEEPSEEK_API_KEY    DeepSeek API 密钥（计划生成与 Agent 对话）
#   DOUBAO_API_KEY      豆包 API 密钥（火山引擎 Ark，视觉识别）
#   SMTP_USER / SMTP_PASSWORD  QQ 邮箱 SMTP 凭据（邮件通知）
#   NOTIFICATION_EMAIL   接收通知的邮箱

# 3. 一键启动
docker compose up --build

# 4. 访问
# 前端 Dashboard : http://localhost:3000
# 后端 API 文档  : http://localhost:8000/docs
# 健康检查       : http://localhost:8000/health
```

### 环境变量参考

| 变量 | 说明 | 必填 |
|------|------|------|
| `DEEPSEEK_API_KEY` | DeepSeek API 密钥 | 是 |
| `DEEPSEEK_BASE_URL` | DeepSeek API 地址（默认 `https://api.deepseek.com`） | 否 |
| `DOUBAO_API_KEY` | 豆包 API 密钥（火山引擎 Ark） | 否（图片导入需要） |
| `DOUBAO_BASE_URL` | 豆包 API 地址 | 否 |
| `DOUBAO_VISION_MODEL` | 视觉模型名称 | 否 |
| `SMTP_HOST` / `SMTP_PORT` | SMTP 服务器地址和端口 | 否（邮件功能需要） |
| `SMTP_USER` / `SMTP_PASSWORD` | SMTP 认证凭据 | 否（邮件功能需要） |
| `NOTIFICATION_EMAIL` | 默认收件邮箱 | 否（邮件功能需要） |
| `ENABLE_SCHEDULER` | 是否启用定时任务（`true` / `false`） | 否 |

## 项目结构

```
StudyPilot/
├── backend/                        # FastAPI 后端
│   ├── app/
│   │   ├── agent/                  # LangGraph Agent
│   │   │   ├── graph.py            # StateGraph 定义（4 节点 + 条件路由）
│   │   │   ├── tools.py            # 17 个 LangChain 工具
│   │   │   ├── state.py            # AgentState 定义（17 个字段）
│   │   │   └── memory_manager.py   # Agent 记忆 CRUD
│   │   ├── api/
│   │   │   ├── deps.py             # 依赖注入（DB session）
│   │   │   └── v1/
│   │   │       ├── router.py       # 路由注册（9 个模块）
│   │   │       └── endpoints/      # API 端点实现
│   │   │           ├── agent.py        # Agent 对话 / 唤醒
│   │   │           ├── assignment.py   # 作业 CRUD + 导入
│   │   │           ├── plan.py         # AI 计划生成
│   │   │           ├── schedule.py     # 课表 CRUD + 导入
│   │   │           ├── scheduler.py    # 调度分析
│   │   │           ├── schedule_config.py # 定时任务配置
│   │   │           ├── study_tasks.py  # 学习任务 CRUD
│   │   │           └── demo.py         # 演示接口
│   │   ├── models/                 # SQLAlchemy 数据模型（7 张表）
│   │   ├── schemas/                # Pydantic 请求/响应模型
│   │   ├── services/               # 业务逻辑层
│   │   │   ├── scheduler.py        # 调度引擎（风险计算 + 紧急度排序）
│   │   │   ├── deepseek.py         # DeepSeek Chat API 封装
│   │   │   ├── prompts.py          # AI 提示词工程（7 条强制规则）
│   │   │   ├── vision_service.py   # 豆包视觉模型接入
│   │   │   └── email_service.py    # 邮件模板与发送
│   │   ├── crud/                   # 通用 CRUD 操作
│   │   ├── config.py               # 配置管理（Pydantic Settings）
│   │   ├── database.py             # 异步数据库引擎
│   │   └── main.py                 # FastAPI 应用入口 + 生命周期
│   ├── alembic/                    # 数据库迁移（5 个版本）
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
├── frontend/                       # Next.js 前端
│   └── src/
│       ├── app/                    # App Router（layout, page, globals）
│       ├── components/             # React 组件
│       │   ├── AgentChat.tsx       # Agent 对话界面
│       │   ├── schedule-card.tsx   # 今日课表卡片
│       │   ├── assignment-card.tsx # 作业管理卡片
│       │   ├── task-card.tsx       # 学习任务卡片
│       │   ├── plan-dialog.tsx     # 计划生成弹窗
│       │   ├── schedule-analysis.tsx # 调度分析面板
│       │   ├── ScheduleImport.tsx  # 图片课表导入
│       │   ├── AssignmentImport.tsx # 图片作业导入
│       │   ├── SendPlanEmailDialog.tsx # 邮件推送
│       │   └── ui/                 # 基础 UI 组件（shadcn/ui 风格）
│       └── lib/                    # API 客户端、类型定义、工具函数
├── docs/                           # 文档
│   ├── 作品说明书.md
│   ├── 报名表信息.md
│   └── 技术文档.md
├── docker-compose.yml
└── README.md
```

## API 文档

启动后端后访问 `http://localhost:8000/docs` 查看 Swagger 交互式文档。

### 学习任务 `/api/v1/tasks`

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/` | 获取任务列表（支持 `status`、`priority` 筛选） |
| GET | `/{task_id}` | 获取单个任务详情 |
| POST | `/` | 创建任务 |
| PATCH | `/{task_id}` | 更新任务字段 |
| PATCH | `/{task_id}/status` | 更新任务状态（`todo` / `in_progress` / `completed`） |
| DELETE | `/{task_id}` | 删除任务 |

### 计划生成 `/api/v1`

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/generate-plan` | AI 生成 7 天学习计划，自动避让上课时间 |

### 调度分析 `/api/v1/scheduler`

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/analyze` | 任务风险分析 + 紧急度排序 + 可选 AI 计划再生 |

### 课表管理 `/api/v1/schedule`

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/import` | Excel (.xlsx) 批量导入课表 |
| POST | `/import-image` | 图片/截图智能识别导入课表 |
| POST | `/parse` | 自然语言文本解析课表 |
| POST | `/batch-import` | 批量导入预解析的 JSON 课表 |
| GET | `/` | 获取课表列表 |
| PUT | `/{schedule_id}` | 更新单条课表 |
| DELETE | `/{schedule_id}` | 删除单条课表 |

### 作业管理 `/api/v1/assignments`

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/import` | Excel (.xlsx) 批量导入作业 |
| POST | `/import-image` | 图片/截图智能识别导入作业 |
| POST | `/batch-import` | 批量导入预解析的 JSON 作业 |
| GET | `/` | 获取活跃作业列表 |
| PUT | `/{assignment_id}` | 更新作业 |
| DELETE | `/{assignment_id}` | 删除作业 |
| PATCH | `/{assignment_id}/status` | 更新作业状态（`pending` / `completed` / `archived`） |

### Agent 对话 `/api/v1/agent`

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/chat` | Agent 对话入口，支持 NLU 意图映射和工具调用 |
| POST | `/wakeup` | Agent 唤醒接口（由 APScheduler 定时触发） |
| GET | `/tools` | 获取全部 17 个可用工具列表 |

### 定时配置 `/api/v1`

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/schedule-config` | 创建/更新定时任务（每日计划推送） |
| GET | `/schedule-config` | 获取定时任务配置列表 |
| DELETE | `/schedule-config/{id}` | 删除定时任务配置 |

## 部署

### Docker 部署（推荐）

```bash
docker compose up --build -d
```

### 前端部署到 Vercel

1. 将项目推送到 GitHub
2. 在 Vercel 中导入项目，设置 Root Directory 为 `frontend`
3. 配置环境变量 `NEXT_PUBLIC_API_URL` 为后端公网地址
4. Deploy

### 后端部署到 Render / Railway

1. 创建 Web Service，Root Directory 设为 `backend`
2. Build Command: `pip install -r requirements.txt`
3. Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. 配置所有环境变量（参考 `.env.example`）
5. 生产环境设置 `DEBUG=false`、`ENABLE_SCHEDULER=true`

## License

MIT
