# RAGAgent — 多模态 RAG 知识图谱问答系统

基于知识图谱的多模态检索增强生成（Multi-Modal RAG）问答系统。支持 PDF/DOCX/PPTX/图片等多格式文档上传，通过自动化 Pipeline 构建知识图谱，再基于图谱实现智能问答与探索。

---

## 目录

- [一、项目使用指南](#一项目使用指南)
  - [环境要求](#环境要求)
  - [快速启动](#快速启动)
  - [功能导航](#功能导航)
  - [完整使用流程](#完整使用流程)
- [二、项目实现过程](#二项目实现过程)
  - [系统架构](#系统架构)
  - [模块详解](#模块详解)
  - [数据流](#数据流)
  - [技术栈](#技术栈)
- [三、应用场景与解决问题](#三应用场景与解决问题)
  - [解决的问题](#解决的问题)
  - [适用场景](#适用场景)
  - [效果示例](#效果示例)

---

## 一、项目使用指南

### 环境要求

| 依赖 | 版本要求 | 说明 |
|------|---------|------|
| Python | ≥ 3.11 | 后端运行环境 |
| Node.js | ≥ 18 | 前端运行环境 |
| DeepSeek API Key | — | 实体提取 + 问答（必填） |
| 磁盘空间 | ≥ 10GB | 存储文档和知识图谱数据 |

### 快速启动

#### 1. 配置环境变量

```bash
cd RAGAgent
cp backend/.env.example backend/.env
```

编辑 `backend/.env`，填入你的 DeepSeek API Key：

```ini
DEEPSEEK_API_KEY=sk-your-key-here
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
```

#### 2. 启动后端

**Windows（PowerShell）：**
```powershell
cd RAGAgent
backend\.venv\Scripts\Activate.ps1
uvicorn backend.main:app --port 8001
```

**Linux / Mac：**
```bash
cd RAGAgent
source backend/.venv/bin/activate
uvicorn backend.main:app --port 8001
```

#### 3. 启动前端

新开一个终端：

```bash
cd RAGAgent/frontend
npm run dev
```

#### 4. 访问系统

打开浏览器访问 **http://localhost:5173**

---

### 功能导航

系统共 7 个核心功能页面，左侧菜单栏切换：

```
┌─────────────────────────────────────┐
│  📊 仪表盘       ← 系统概览         │
│  📄 文档管理     ← 上传/索引文档     │
│  🔗 知识图谱     ← 可视化浏览       │
│  💬 问答         ← 基于KG的问答     │
│  🔍 搜索         ← 实体/路径/子图   │
│  📚 关联知识库   ← 文档分组管理      │
│  🤖 智能体       ← 任务型分析       │
└─────────────────────────────────────┘
```

### 完整使用流程

#### 流程一：上传文档 → 构建知识图谱

```
① 文档管理 → 点击「上传文档」选择 PDF/DOCX/PPTX 文件
② 上传后自动启动索引 Pipeline（约 10-60 秒）
③ 等待状态变为「indexed」
④ 知识图谱页面 → 查看自动构建的图谱
```

支持格式：

| 格式 | 扩展名 | 解析方式 |
|------|--------|---------|
| PDF | `.pdf` | magic-pdf + PyMuPDF 兜底 |
| Word | `.docx` `.doc` | python-docx 原生解析 |
| PPT | `.pptx` `.ppt` | python-pptx 原生解析 |
| 图片 | `.png` `.jpg` `.jpeg` | OCR（需 MinerU） |
| 网页 | `.html` | 直接读取文本 |

支持 OCR 语言：`ch`（中文）、`en`（英文）、`japan`（日语）、`korean`（韩语）、`french`（法语）、`german`（德语）

#### 流程二：知识图谱问答

```
① 问答页面 → 输入问题（如"知识库中有哪些技术？"）
② Agent 自动调用 KG 工具搜索实体
③ 返回答案 + 工具调用轨迹 + 引用节点
④ 可勾选「关联知识库」限定回答范围
```

#### 流程三：搜索与探索

```
① 搜索页面 → 三种搜索模式
   - 实体搜索：按名称/类型过滤
   - 路径发现：两节点间所有路径
   - 子图提取：关键词匹配子图
② 点击结果可跳转到图谱查看详情
```

#### 流程四：智能体分析

```
① 智能体页面 → 选择任务类型
   - 📄 文档分析：分析单篇文档的主题和实体
   - 📚 知识库报告：知识库领域覆盖分析
   - 🔄 实体对比：对比两个实体的关联
② 选择目标 → 点击「开始分析」
③ 查看 LLM 生成的结构化报告
```

---

## 二、项目实现过程

### 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                       前端层 (React + Vite)                  │
│  仪表盘 │ 文档管理 │ 知识图谱 │ 问答 │ 搜索 │ 知识库 │ 智能体 │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTP (REST API)
┌──────────────────────────▼──────────────────────────────────┐
│                      后端层 (FastAPI)                        │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────────┐ │
│  │ 文档路由  │ │ 索引路由 │ │ KG 路由  │ │ 问答/搜索路由  │ │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └───────┬────────┘ │
│       │            │            │                │          │
│  ┌────▼────────────▼────────────▼────────────────▼────────┐ │
│  │                    服务层                               │ │
│  │  DocumentService │ IndexingService │ KGService          │ │
│  │  QAService │ SearchService │ AgentService               │ │
│  └────────────────────────┬───────────────────────────────┘ │
│                           │                                  │
│  ┌────────────────────────▼───────────────────────────────┐ │
│  │                  Pipeline 层                            │ │
│  │  TextAssembler → EntityExtractor → KGBuilder → QAAgent │ │
│  └────────────────────────┬───────────────────────────────┘ │
│                           │                                  │
│  ┌────────────────────────▼───────────────────────────────┐ │
│  │                  存储层 (FileStore)                      │ │
│  │  JSON/JSONL 原子读写 │ KG 文件管理                      │ │
│  └─────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│                   外部依赖                                   │
│  MinerU (magic-pdf) │ DeepSeek API │ LangGraph │ NetworkX   │
└─────────────────────────────────────────────────────────────┘
```

### 模块详解

#### M1: 文档管理（Document Management）

```
上传流程:
  用户文件 → 客户端校验(扩展名/大小) → POST /api/v1/documents/upload
  → 存储到 backend/data/uploads/{doc_id}_{filename}
  → 注册到 docs_index.json → 返回 doc_id

删除级联:
  DELETE /api/v1/documents/{doc_id}
  → 移除 index 记录
  → 删除二进制文件
  → 从 KG 移除该文档贡献的节点和边
  → 删除关联的 Job 目录
```

#### M2: 文档解析（MinerU Pipeline）

```
解析策略（按优先级）:
  ① magic-pdf CLI → PDF/DOCX/PPTX 专用解析器
  ② python-pptx/python-docx → PPTX/DOCX 原生解析（无需 LibreOffice）
  ③ PyMuPDF → PDF 文本提取兜底
  ④ raw text fallback → 非二进制文件直接读文本

输出: *_content_list.json → blocks[{type, page_idx, text, ...}]
```

#### M3: 实体提取（Entity Extraction）

```
输入: PageText（分页文本）
流程: PageText → _assemble_input() → DeepSeek LLM → JSON 实体数组
过滤: alignment_status ∈ {match_exact, match_greater, match_lesser}
重试: LLM 调用失败自动重试 2 次
输出: AnnotatedDocument {text, extractions[{entity, type, char_interval, alignment}]}
```

#### M4: 知识图谱构建（KG Builder）

```
节点: ID = {type_prefix}_{name_slug}_{idx}
      去重键 = (name.lower(), type)
      例: tech_transformer_0, org_google_1

边:   CO_OCCURS_IN（同页共现）
      去重键 = (min(source, target), doc_id, page)
      每页 O(N²) 枚举所有实体配对

合并: merge_with_global → 先清除旧数据 → 去重写入全局 KG
```

#### M5: 知识图谱存储（KG Storage）

```
存储: backend/data/kg/kg_nodes.json + kg_edges.json
查询: NetworkX 图算法
  - degree() → 节点度数
  - degree_centrality() → 中心性
  - single_source_shortest_path_length() → N-hop 邻居
  - all_simple_paths() → 多路径发现
  - density() → 图密度

过滤: type / doc_id / confidence 多维过滤
缓存: lazy-load + invalidate_cache() 保证数据一致性
```

#### M6: Agentic RAG 问答（QA Agent）

```
架构: LangGraph ReAct Agent
工具:
  - search_entities(query) → 模糊搜索实体
  - get_neighbors(entity, hops) → N-hop 邻居
  - get_entities_by_type(type) → 按类型列实体
  - describe_graph() → KG 全局概览

流程:
  Question → Agent 判断(是否KG相关)
  → 相关 → 多步工具调用 → 推理 → 答案
  → 无关 → 直接回答
  → 无信息 → 诚实说明 + 通用知识

Fallback: LangGraph 不可用时降级为直接 LLM 调用
```

#### M7: 搜索与发现（Search & Discovery）

```
实体搜索: case-insensitive substring + type 过滤 + degree 排序
路径搜索: nx.all_simple_paths() → 返回所有简单路径
子图提取: 关键词匹配节点 + 可选邻居展开
```

#### M8: 系统管理（System Management）

```
健康检查: 5 组件（api / deepseek_api / storage / mineru / langextract）
全局统计: 文档数 / KG 规模 / 查询数 / 存储用量
支持格式: 9 种格式 / 6 种 OCR 语言
```

#### M9: 关联知识库（Knowledge Base）

```
功能: 将文档分组为知识库
存储: backend/data/kb_index.json
关联: 问答时可选择 KB，自动限定搜索范围
```

#### M10: 智能体（Agent）

```
三种任务:
  - 文档分析 → 主题 + 关键实体 + KG 关联
  - 知识库报告 → 领域覆盖 + 实体分布
  - 实体对比 → 属性 + 关系 + 共同邻居
```

### 数据流

```
PDF/DOCX/PPTX
  → M2 MinerU/PyMuPDF/docx原生解析 → content_list.json
  → TextAssembler → PageText[]
  → M3 EntityExtractor (DeepSeek LLM) → AnnotatedDocument[]
  → M4 KGBuilder → nodes[] + edges[]
  → FileStore.merge_kg() → 全局 KG
  → M5 KGService (NetworkX) → 图查询
  → M6 QAAgent (LangGraph ReAct) → 问答
  → M7 SearchService → 搜索
  → M8 System → 监控
  → M9 KnowledgeBase → 文档分组
  → M10 AgentService → 智能分析
```

### 技术栈

#### 后端

| 类别 | 技术 | 用途 |
|------|------|------|
| 框架 | FastAPI | ASGI Web 框架 |
| 验证 | Pydantic v2 | 请求/响应模型 |
| LLM | langchain-openai | DeepSeek API 调用 |
| Agent | LangGraph | ReAct Agent |
| 图分析 | NetworkX | 图算法 |
| 文档解析 | magic-pdf / PyMuPDF | PDF 解析 |
| 文档解析 | python-pptx / python-docx | Office 原生解析 |
| 存储 | JSON / JSONL | 文件级存储 |

#### 前端

| 类别 | 技术 | 用途 |
|------|------|------|
| 框架 | React 18 | UI 构建 |
| 构建 | Vite 6 | 快速 HMR |
| 样式 | Tailwind CSS | 原子化 CSS |
| 可视化 | D3.js | 力导向图 |
| 路由 | React Router 6 | 页面导航 |

---

## 三、应用场景与解决问题

### 解决的问题

#### 问题一：文档知识分散，难以关联

**痛点：** 研究人员和学生经常有大量 PDF 论文、Word 报告、PPT 演示稿，分散在文件夹中。想查找某个概念出现在哪些文档中、想了解文档之间的关联关系，非常困难。

**解决方案：** RAGAgent 自动解析所有文档，提取命名实体（技术、人物、组织、地点、概念），构建知识图谱。文档间的共现实体自动生成关联边，形成跨文档的知识网络。在知识图谱中一目了然地看到："Transformer"这个概念出现在 5 篇文档中，"Vaswani"这个人物关联了 3 篇论文。

#### 问题二：文档内容查找效率低

**痛点：** 传统的 Ctrl+F 只能精确匹配关键词，无法理解语义。想找"有哪些关于深度学习的文档"需要在多个 PDF 中手动翻阅。

**解决方案：** 
- **实体搜索** — 输入"深度学习"，模糊匹配所有相关实体和文档
- **路径发现** — 从"Transformer"到"BERT"有多少条路径？系统自动找出所有关联
- **子图提取** — 搜索"GAN"，自动提取相关概念和文档的子图

#### 问题三：跨文档的知识问答

**痛点：** 读完几篇论文后，想综合性地问"这些论文中提出的方法有哪些共同点？"只能凭记忆回想，或者重新翻阅。

**解决方案：** Agentic RAG 问答。系统基于知识图谱执行多步推理：
1. 搜索相关实体和文档
2. 获取实体邻居和关联
3. 综合 KG 信息 + LLM 推理 → 给出有依据的答案
4. 答案附带引用节点，可追溯来源

#### 问题四：文档解读成本高

**痛点：** 拿到一篇新论文，需要花时间阅读全文才能理解核心内容。

**解决方案：** 智能体文档分析功能。一键分析文档：
- 自动识别文档核心主题
- 提取关键实体（技术、人物、概念）
- 展示文档在 KG 中的位置
- 关联的其他文档

#### 问题五：知识库管理混乱

**痛点：** 文档越来越多，不同主题的文档混在一起，难以组织。

**解决方案：** 关联知识库功能。将文档按主题分组为知识库（如"深度学习与AI"、"气候变化与生态"），问答时可选择特定知识库限定搜索范围。

### 适用场景

#### 📚 学术研究

```
场景: 研究生/博士在写论文时阅读大量文献
用法:
  ① 上传所有参考文献 PDF
  ② 系统自动构建领域知识图谱
  ③ 搜索"有哪些关于 attention mechanism 的论文"
  ④ 路径发现"Transformer"到"BERT"的发展脉络
  ⑤ 问答"这些模型中哪个在机器翻译上表现最好？"
```

#### 📊 企业知识管理

```
场景: 团队有大量技术文档、产品手册、会议 PPT
用法:
  ① 上传所有技术文档到系统
  ② 按项目/产品线创建知识库
  ③ 新成员入职 → 智能体分析核心文档
  ④ 跨项目搜索 → 快速找到相关技术资料
  ⑤ 问答 → "我们产品的某某功能基于什么技术？"
```

#### 🏫 教学与课程

```
场景: 教师有多门课程的教学材料
用法:
  ① 上传课程 PPT、论文、参考书
  ② 按课程创建知识库
  ③ 学生搜索课程相关概念
  ④ 智能体对比不同课程中的技术方法
  ⑤ 问答 → "这门课讲了哪些机器学习算法？"
```

### 效果示例

#### 知识图谱可视化

文档中的实体自动构建为力导向图，不同类型用不同颜色标识：

```
🔵 技术 (TECHNOLOGY) — Transformer, BERT, ResNet
🟡 组织 (ORGANIZATION) — Google, Stanford, OpenAI
🔴 人物 (PERSON) — Vaswani, LeCun, Bengio
🟢 地点 (LOCATION) — Beijing, San Francisco
🟣 概念 (CONCEPT) — self-attention, transfer learning
```

#### 问答效果

```
用户: "这些论文中提到了哪些技术？"
Agent: 搜索实体 → 按类型过滤 → 获取邻居 → 推理
回答: "根据知识图谱，涉及以下技术：
  💻 深度学习框架: PyTorch, TensorFlow
  🤖 模型架构: Transformer, ResNet, VGG16
  📊 优化方法: Adam, SGD, GroupKFold
  🔬 其他: SHAP, LightGBM, PCA"
```

#### 路径发现效果

```
用户: "从 Transformer 到 BERT 的路径"
结果: Transformer → self-attention → BERT (长度: 2)
      Transformer → Vaswani → NLP → BERT (长度: 3)
      Transformer → Google → BERT (长度: 2)
```

---

## API 端点总览

系统共 **32 个 REST API 端点**：

| 分组 | 前缀 | 端点数 | 说明 |
|------|------|--------|------|
| A — Documents | `/documents` | 4 | 上传/列表/详情/删除 |
| B — Indexing | `/index` | 4 | 启动/状态/结果/取消 |
| C — KG | `/kg` | 6 | 节点/边/邻居/统计/导出 |
| D — Query | `/query` | 4 | 问答/批量/历史 |
| E — Search | `/search` | 3 | 实体/路径/子图 |
| F — System | `/system` | 4 | 健康/统计/格式/演示 |
| G — Knowledge Base | `/kb` | 7 | CRUD + 文档关联 |
| H — Agent | `/agent` | 5 | 文档分析/知识库报告/实体对比 |

---

## 项目结构

```
RAGAgent/
├── backend/                    # FastAPI 后端
│   ├── main.py                 # 应用入口，服务注册
│   ├── routers/                # 8 个路由模块
│   ├── services/               # 8 个服务模块
│   ├── pipeline/               # 4 个 Pipeline 模块
│   ├── storage/                # 文件存储层
│   └── models/                 # Pydantic 数据模型
├── frontend/                   # React + Vite 前端
│   └── src/
│       ├── app/components/     # 页面/布局/UI 组件
│       └── lib/                # 工具函数
├── mineru_mvp/                 # MinerU 解析引擎（独立 venv）
├── langextract_src/            # LangExtract 提取引擎（独立 venv）
└── docs/                       # 文档
```
