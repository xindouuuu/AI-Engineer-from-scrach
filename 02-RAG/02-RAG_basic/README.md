# 02-RAG_basic：RAG 核心知识点代码示例

> 每个文件对应一个知识点，可独立运行，无需 API Key。

## 目录

| 文件 | 主题 |
|------|------|
| `01-wash_Data.py` | 数据清洗：去噪、去重、标准化 |
| `02-pdf-load.py` | 文档解析：PDF / Word / HTML / MD |
| `03-chunking_ps.py` | 分块策略：固定窗口、句子、语义分块对比 |
| `04-langchain_text_splitter.py` | LangChain 文本分块器用法 |
| `05-sentence_transformer.py` | SentenceTransformer 编码与向量归一化 |
| `06-vector_database.py` | FAISS 向量数据库：构建索引 + Top-K 检索 |
| `07-vector_search.py` | 向量检索（语义相似度） |
| `08-bm25_search.py` | 关键词检索（BM25） |
| `09-hybrid_search.py` | 混合检索：向量 + BM25 线性加权融合 |
| `10-rrf_search.py` | RRF 多路排名融合 |
| `11-reranking.py` | Step-back 检索 & Cross-Encoder 重排序 |
| `12-mmr_crossencoder.py` | MMR 去冗余选择 & Cross-Encoder 精排 |

## 安装依赖

```bash
pip install -r requirements.txt
```

## 模型说明

| 用途 | 模型 | 运行方式 |
|------|------|----------|
| Embedding | `BAAI/bge-small-zh-v1.5` | 本地（首次自动下载） |
| 向量索引 | FAISS `IndexFlatIP` | 本地 |
| 关键词检索 | BM25 + jieba 分词 | 本地 |


## 学习note

#### basic flow
- 基础：wash data -> chunck -> embeding -> similarity search -> llm

#### similarity/vector search
- faiss: vector search lib.他是一个计算两个向量在数学/物理空间中的距离的算法库。如果你的embedding是根据语义embedding的，那么faiss的vector search就是找的语义最相似的top K.

#### keywords search
- bm25: keywords search algorithm, 
- jieba: Chinese words tokenization,用法：jieba分词，bm25来做keywords search

#### hybrid search
- hybrid search: 就是分别做bm25 keywords search和similarity search,然后归一化两边结果使得可以比较，再加上一个similarity和keywords的权重，算出最终的score，得到top-K。

#### rrf search
- rrf search: 不需要做归一化，不依赖分数绝对值，只使用各路排名位置

#### reranking
- step back: 对用户原始问题生成一个更抽象的"退一步"问题，两路检索后合并上下文，让 LLM 同时拥有具体细节与背景知识。
- Reranking: 用bi-coder进行粗排，再用cross-encoder进行精排。
- bi-encoder: 对 query和doc 独立编码，交互信息不足，速度快 (similarity searc)
- cross-encoder: 把 query 与 doc 拼在一起打分，精度更高但慢 (similarity search).

#### faiss, bi-encoder, cross-encoder
- faiss是一个用来存储和计算向量的“计算引擎”（或算法库），真正的逻辑是：你先使用一个 Bi-Encoder 模型（比如一个基于 Transformer 的 Embedding 模型）把你的文本转化为高维数字向量，然后把这些向量扔给 FAISS，让 FAISS 帮你在内存中进行快速的空间距离计算和搜索。

- Cross-Encoder 不生成向量。它的输出非常简单直接：只输出一个代表相似度的“分数值”（比如 0 到 1 之间的浮点数）。

- 流程：（问题和doc）通过 Bi-Encoder 转化为向量，扔进 FAISS，在100万级向量中闪电搜索，与问题拼接，两两配对喂给 Cross-Encoder，输出分数，按分数从高到低重新排序

#### MMR
- MMR: 去冗余，在粗召回结果上提升多样性，如果和selected doc相似度高，惩罚性降低score。

#### 典型 RAG 串联
- Query → Bi-Encoder Top-K →（可选 MMR）→ Cross-Encoder Top-N → LLM