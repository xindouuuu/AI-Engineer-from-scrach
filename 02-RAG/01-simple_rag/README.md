# 01-simple_rag：最小 RAG 闭环实现

> 模型：DeepSeek | 向量库：FAISS | 框架：纯 Python（无 LangChain）

## 架构图

```
【离线流水线】
文档文件 (PDF/Word/HTML/MD/TXT)
  └─ DocumentParser   解析 + 清洗
  └─ TextChunker      滑动窗口分块（含重叠）
  └─ Embedder         批量调用 Embedding API
  └─ VectorStore      写入 FAISS 索引并持久化

【在线问答】
用户 Query
  └─ Embedder         Query 向量化
  └─ VectorStore      FAISS Top-K 检索
  └─ Retriever        (可选) MMR 去冗余
  └─ Generator        拼装 Prompt → DeepSeek 生成答案
```

## 代码设计流程图

```
┌─────────────────────────────────────────────────────────────────────┐
│                        【离线索引阶段】                               │
│                                                                     │
│  PDF / Word / HTML / MD / TXT                                       │
│            │                                                        │
│            ▼  document_parser.py                                    │
│  ┌─────────────────────┐                                            │
│  │   DocumentParser    │  多格式解析 + 清洗噪声字符                   │
│  └──────────┬──────────┘                                            │
│             │  纯文本列表                                            │
│             ▼  chunker.py                                           │
│  ┌─────────────────────┐                                            │
│  │    TextChunker      │  固定窗口分块（size=500, overlap=50）        │
│  └──────────┬──────────┘                                            │
│             │  chunks[]                                             │
│             ▼  embedder.py                                          │
│  ┌─────────────────────┐                                            │
│  │      Embedder       │  SentenceTransformer 本地推理               │
│  │                     │  模型：BAAI/bge-small-zh-v1.5              │
│  │                     │  normalize_embeddings=True（L2 归一化）     │
│  └──────────┬──────────┘                                            │
│             │  float32 向量矩阵（dim=512）                           │
│             ▼  vector_store.py                                      │
│  ┌─────────────────────┐                                            │
│  │    VectorStore      │  faiss.IndexFlatIP 写入 + 持久化到磁盘      │
│  └─────────────────────┘                                            │
│                  faiss.index / chunks.pkl / meta.json               │
└─────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│                        【在线问答阶段】                               │
│                                                                     │
│  用户 Query                                                         │
│       │                                                             │
│       ▼  embedder.py                                                │
│  ┌─────────────────────┐                                            │
│  │      Embedder       │  同离线同模型：bge-small-zh-v1.5            │
│  └──────────┬──────────┘                                            │
│             │  query_vec（dim=512，已归一化）                        │
│             ▼  vector_store.py                                      │
│  ┌─────────────────────┐                                            │
│  │    VectorStore      │  IndexFlatIP.search() → Top-K 候选         │
│  │                     │  内积 = 余弦相似度（归一化后等价）           │
│  └──────────┬──────────┘                                            │
│             │  (score, chunk)[]                                     │
│             ▼  retriever.py                                         │
│  ┌─────────────────────┐                                            │
│  │      Retriever      │  MMR 去冗余 → 最终上下文 chunks             │
│  └──────────┬──────────┘                                            │
│             │  context_str                                          │
│             ▼  generator.py                                         │
│  ┌─────────────────────┐                                            │
│  │      Generator      │  拼装 Prompt → DeepSeek Chat API           │
│  │                     │  模型：deepseek-chat                       │
│  │                     │  base_url：api.deepseek.com                │
│  └──────────┬──────────┘                                            │
│             │                                                       │
│             ▼                                                       │
│         最终答案（流式 / 非流式）                                     │
└─────────────────────────────────────────────────────────────────────┘

                     ┌─────────────────────┐
                     │    pipeline.py      │
                     │    RAGPipeline      │  统一编排以上所有步骤
                     │    .build_index()   │  → 离线阶段入口
                     │    .ask()           │  → 在线阶段入口
                     └─────────────────────┘

  模型总览
  ┌─────────────────┬───────────────────────────┬────────────────┐
  │ 阶段            │ 模型                       │ 运行方式       │
  ├─────────────────┼───────────────────────────┼────────────────┤
  │ Embedding       │ BAAI/bge-small-zh-v1.5    │ 本地（无需Key）│
  │ 向量索引        │ FAISS IndexFlatIP          │ 本地           │
  │ 生成（LLM）     │ deepseek-chat              │ API（需Key）   │
  └─────────────────┴───────────────────────────┴────────────────┘
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置 API Key

在项目根目录 `.env` 中填写：

```
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxx
```

### 3. 运行演示

```bash
# 运行预设4个演示问题
python main.py --demo

# 交互式问答
python main.py

# 流式输出 + 强制重建索引
python main.py --stream --rebuild

# 自定义文档目录
python main.py --doc-dir ./my_docs --top-k 5
```

## 文件结构

```
01-simple_rag/
├── main.py                 # 入口脚本
├── requirements.txt        # 依赖
├── docs/                   # 示例知识库文档
│   ├── company_hr_policy.md
│   └── product_manual.md
├── index/                  # 自动生成：FAISS 索引文件
│   ├── faiss.index
│   ├── chunks.pkl
│   └── meta.json
└── rag/
    ├── __init__.py
    ├── pipeline.py         # 总装：RAGPipeline
    ├── document_parser.py  # Step1: 多格式文档解析
    ├── chunker.py          # Step2: 滑动窗口分块
    ├── embedder.py         # Step3: 批量 Embedding
    ├── vector_store.py     # Step4: FAISS 向量存储
    ├── retriever.py        # Online: Top-K + MMR 检索
    └── generator.py        # Online: DeepSeek 生成
```

## 核心设计决策

| 问题 | 选择 | 原因 |
|------|------|------|
| 向量索引 | FAISS IndexFlatIP | 小规模精确检索，无需调参 |
| 相似度 | 余弦相似度 | L2 归一化后内积 = 余弦，FAISS 原生支持 |
| 去冗余 | MMR | 平衡相关性与多样性，避免重复上下文 |
| Embedding | BAAI/bge-small-zh-v1.5 | 本地 SentenceTransformer，无需 API Key |
| 分块策略 | 固定窗口 + 重叠 | 简单可靠，overlap 保留块间上下文 |

## 生产建议

- **嵌入缓存**：对已处理文件用哈希跳过，避免重复调用 API
- **增量更新**：文件变更时只重建变更块的向量
- **ANN 升级**：文档 > 10万块时换用 `IndexIVFFlat` 或 `HNSW`
- **混合检索**：加入 BM25 做关键字检索，两路结果 RRF 融合
- **重排序**：加 Cross-Encoder（如 `bge-reranker`）精排 Top-K 结果


## 学习note

### Faiss
- Faiss只是一个lib, 真正的、达到 MySQL 级别（具备完整数据库管理能力）的叫向量数据库（Vector Database），例如 Milvus, Qdrant, Pinecone, Chroma。像 Milvus, Qdrant 这样的向量数据库，其底层的核心检索算法往往就是封装了 Faiss。它们把 Faiss 当作“发动机”，并在外面包裹了分布式架构、磁盘持久化存储、元数据过滤等功能，从而做成了“MySQL 级别”的数据库。Faiss 的核心使命就是提供极致速度的 Top-K Search（最近邻搜索）。


- 运行在你的本地硬件上当你使用 Faiss 时，所有的计算（向量内存存储、索引构建、相似度计算）都直接消耗你当前运行代码的那台机器的资源。Faiss 检索速度极快的原因之一，是因为它默认把所有的向量数据和索引结构都加载在本地内存（RAM）或显存（VRAM）中。

- 内存限制： 如果你的向量数据量极其庞大（比如几百 GB），你本地机器的内存塞不下，Faiss 就会崩溃。

- 缺乏管理功能： 它不支持像 SQL 那样方便的动态删除、修改某一条数据，每次有大批新数据加入，通常需要重新在本地训练和构建索引。

### Faiss & Eembeding

- Embedding 模型赋予了数据“灵魂（语义）”，而 Faiss 提供了寻找邻居的“超能力（Top-K 速度）”。

- 文本之所以能产生“语义相似度”，是因为你在把文本丢给 Faiss 之前，先通过了大语言模型的 Embedding 模块（如 OpenAI 的 text-embedding-3 或 BGE 模型）。文本大模型将文本中蕴含的“人类语义”编码映射成了高维空间里的“坐标”。语义相近的话（比如“我很开心”和“我极其兴奋”），被模型转化出来的向量坐标就会靠得非常近。

- Faiss 的本质： 它是一个纯数学/几何计算工具。它只负责算两个多维点之间的空间距离是否接近。

### Hugging Face

- Hugging Face（常被称为 AI 界的 GitHub）本质上就是一个专门针对机器学习和 AI 模型的托管平台与开源社区。GitHub 核心托管的是代码（Code）。Hugging Face 核心托管的是模型权重文件（Model Weights）、数据集（Datasets）以及 AI 交互应用（Spaces）。


### MMR (Maximal Marginal Relevance)（最大边际相关性）

- 是一种平衡“相关性”和“多样性”，专门消除冗余信息的去重重排算法。

- 控制平衡的神秘参数：\(\lambda \) (Lambda)在写代码（如 LangChain 框架中的 max_marginal_relevance_search）时，你会看到一个关键参数：lambda_mult（或者 \(\lambda \)），它的取值在 0 到 1 之间，用来控制天平的倾斜：\(\lambda = 1\)：纯相似度搜索。 完全不考虑多样性，谁和问题最像就无脑选谁（等于传统的 Top-K）。\(\lambda = 0\)：纯多样性搜索。 完全不管和用户问题相关不相关，只挑那些彼此长得最不一样的数据（一般不这么干，会搜出一堆废话）。\(\lambda = 0.5\)（常用默认值）： 完美对半分，既要考虑和问题的相关性，又要考虑结果之间不重复。

- 常见代码运行流程在 LangChain 等 RAG 管道中，MMR 内部通常需要配置两个参数：fetch_k：先从向量数据库捞出一大批相关的候选数据（比如先捞 20 条最相似的）。k：在 20 条候选里，运行 MMR 算法，剔除长得太像的，最后精选出 k 条（比如 4 条）最具代表性的数据返回。