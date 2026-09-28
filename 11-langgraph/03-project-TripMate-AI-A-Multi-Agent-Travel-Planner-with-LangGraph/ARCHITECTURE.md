# 🔍 TripMate AI — 调用流程详解

> 本文是 [README.md](./README.md) 的补充，聚焦**代码级调用链**：从 `python app.py` 到浏览器渲染出行程，中间每一层发生了什么、为什么这么写。
>
> README 回答「这个系统由什么组成」，本文回答「一次请求是怎么跑完的」。

---

## 目录

- [一、启动期：`python app.py`](#一启动期python-apppy)
- [二、请求期总览](#二请求期总览)
- [三、请求期分阶段拆解](#三请求期分阶段拆解)
- [四、流式的四层实现](#四流式的四层实现)
- [五、状态在 agent 之间怎么流动](#五状态在-agent-之间怎么流动)
- [六、设计要点与已知取舍](#六设计要点与已知取舍)

---

## 一、启动期：`python app.py`

一条 import 链把所有重对象建好，**之后不再重建**。

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'fontFamily': 'Inter, "Segoe UI", system-ui, sans-serif',
    'background': '#1C1F24',
    'primaryColor': '#3D4F5F',
    'primaryTextColor': '#E8E6E3',
    'primaryBorderColor': '#7A91A8',
    'lineColor': '#9AABB8',
    'textColor': '#E8E6E3',
    'mainBkg': '#2A3038',
    'nodeBorder': '#7A91A8',
    'clusterBkg': '#24292F',
    'clusterBorder': '#6B7C8A',
    'titleColor': '#D4C4A8',
    'edgeLabelBackground': '#2A3038'
  }
}}%%

flowchart TB
    Entry["python app.py"]

    subgraph ImportChain["📦 import 连锁（模块级，只执行一次）"]
        direction TB
        I1["app.py:7<br/>from frontend import create_router"]
        I2["frontend/routes.py:9<br/>from backend.runner import ..."]
        I3["backend/runner.py:6<br/>from backend.graph import travel_graph"]

        subgraph Build["graph.py:27 build_travel_graph()"]
            direction TB
            B1["backend/agents/*<br/>4 个 ReAct agent 模块级构建"]
            B2["backend/llm.py<br/>ChatOpenAI · deepseek<br/>缺 key 直接 raise"]
            B3["backend/tools/langchain_tools.py<br/>@tool 包装"]
            B4["backend/database.py<br/>mkdir data/ + 连 SQLite"]
            B1 --> B2
            B1 --> B3
        end

        I1 --> I2 --> I3 --> Build
    end

    subgraph Mount["🔧 app.py 模块级装配"]
        direction TB
        M1["app.py:18<br/>mount /static → StaticFiles"]
        M2["app.py:23<br/>Jinja2Templates(templates/)"]
        M3["app.py:24<br/>include_router(create_router(templates))"]
        M1 --> M2 --> M3
    end

    Serve["app.py:28<br/>uvicorn.run('app:app', reload=True)"]

    Entry --> ImportChain --> Mount --> Serve

    classDef entry fill:#4A3F42,stroke:#C4A7A7,stroke-width:1.5px,color:#F0E6E6
    classDef imp fill:#3D4F5F,stroke:#7A91A8,stroke-width:1.5px,color:#E4ECF2
    classDef build fill:#3A4A3C,stroke:#8FB89B,stroke-width:1.5px,color:#E6F0E8
    classDef mount fill:#4A453C,stroke:#C9B896,stroke-width:1.5px,color:#F2EBDD

    class Entry,Serve entry
    class I1,I2,I3 imp
    class B1,B2,B3,B4 build
    class M1,M2,M3 mount
```

### 要点

- **`app.py` 是唯一入口**，且身兼两职：模块级定义 `app` 对象，`__main__` 块里用 uvicorn 起服务。
- `uvicorn.run("app:app", ...)` 传的是**字符串**而非 `app` 对象——这是 `reload=True` 的必要条件，reload 子进程要能重新 `import app`。
- 4 个 ReAct agent、LLM 客户端、SQLite 连接、编译后的 `travel_graph` 全是**模块级单例**。缺 `DEEPSEEK_API_KEY` 在 `llm.py:8` 就 raise，不会拖到第一次请求。
- `backend/config.py` 被 `llm.py` 和 `database.py` 双重 import（标了 `# noqa: F401`），负责 `load_dotenv()` 和设置 SSL 证书路径。
- 等价启动方式：`uvicorn app:app --reload`。想让局域网访问需用 `uvicorn app:app --host 0.0.0.0`，因为 `app.py` 里写死了 `127.0.0.1`。

---

## 二、请求期总览

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'fontFamily': 'Inter, "Segoe UI", system-ui, sans-serif',
    'background': '#1C1F24',
    'primaryColor': '#3D4F5F',
    'primaryTextColor': '#E8E6E3',
    'primaryBorderColor': '#7A91A8',
    'lineColor': '#9AABB8',
    'textColor': '#E8E6E3',
    'mainBkg': '#2A3038',
    'nodeBorder': '#7A91A8',
    'clusterBkg': '#24292F',
    'clusterBorder': '#6B7C8A',
    'titleColor': '#D4C4A8',
    'edgeLabelBackground': '#2A3038'
  }
}}%%

flowchart LR
    subgraph Browser["🖥️ 浏览器"]
        direction TB
        P1["GET /"]
        P2["GET /static/style.css"]
        P3["GET /static/script.js"]
        P4["POST /api/travel/stream"]
    end

    subgraph Server["⚙️ FastAPI 进程"]
        direction TB
        H1["routes.py:17 home()<br/>Jinja2 渲染 index.html"]
        H2["StaticFiles<br/>直接读盘 · 不过路由"]
        H3["routes.py:70<br/>travel_planner_stream()"]
        H4["runner.py:56<br/>stream_travel_agent()"]
        H5["graph.py:27<br/>travel_graph.stream()"]
        H3 --> H4 --> H5
    end

    subgraph External["🌐 外部"]
        direction TB
        E1["DeepSeek"]
        E2["AviationStack"]
        E3["Tavily"]
        E4[("SQLite<br/>data/travel.db")]
    end

    P1 --> H1
    P2 --> H2
    P3 --> H2
    P4 -->|SSE| H3
    H5 --> E1
    H5 --> E2
    H5 --> E3
    H5 --- E4

    classDef br fill:#3D4F5F,stroke:#7A91A8,stroke-width:1.5px,color:#E4ECF2
    classDef sv fill:#36424D,stroke:#8FA3B5,stroke-width:1.5px,color:#E4ECF2
    classDef ex fill:#4A453C,stroke:#C9B896,stroke-width:1.5px,color:#F2EBDD
    classDef store fill:#423A40,stroke:#B89B9B,stroke-width:1.5px,color:#F0E6E6

    class P1,P2,P3,P4 br
    class H1,H2,H3,H4,H5 sv
    class E1,E2,E3 ex
    class E4 store
```

---

## 三、请求期分阶段拆解

### 阶段 A：加载页面（3 个独立 HTTP 请求）

| 请求 | 处理方 | 说明 |
|---|---|---|
| `GET /` | `routes.py:17` `home()` | Jinja2 渲染 `templates/index.html` 后返回 |
| `GET /static/style.css` | `StaticFiles` | **不过任何路由**，直接读磁盘 |
| `GET /static/script.js` | `StaticFiles` | 同上 |

`templates/` 与 `static/` 的区别：

| | `templates/` | `static/` |
|---|---|---|
| 内容 | `index.html`（Jinja2 模板） | `script.js`、`style.css` |
| 谁处理 | **服务端** Python 渲染后再返回 | **原样**吐给浏览器 |
| 挂载 | `Jinja2Templates(directory=...)` | `app.mount("/static", StaticFiles(...))` |
| 触发 | 路由函数返回 `TemplateResponse` | 浏览器看到 `/static/xxx` 自己去拉 |

> `index.html:11` 和 `index.html:152` 里的 `/static` 前缀是 **mount 的 URL 前缀**，不是目录名巧合。改 `app.py:19` 的 mount 路径，HTML 里的引用必须同步改，否则 404。

页面加载后，`script.js:1` 从 `localStorage` 取回上次的 `thread_id`（有则续接对话记忆）。

### 阶段 B：点「Generate Plan」

```text
index.html:60   onclick="sendMessage()"
└─ script.js:198  sendMessage()
   ├─ setLoading(true)              禁用按钮 + 显示 loader
   └─ script.js:124  fetch POST /api/travel/stream  {message, thread_id}
```

### 阶段 C：服务端接住

```text
routes.py:69  @router.post("/api/travel/stream")
   ├─ Pydantic 用 TravelRequest 校验 body（schemas.py）
   ├─ 空消息 → 400 直接返回
   └─ routes.py:99  StreamingResponse(iterate_in_threadpool(event_stream()))
                    media_type="text/event-stream"
                    Cache-Control: no-cache        ← 防浏览器缓存
                    X-Accel-Buffering: no          ← 禁止 Nginx 缓冲
```

### 阶段 D：图执行

父图是**纯线性**的（`graph.py:18-22`）：

```text
START → flight_agent → hotel_agent → itinerary_agent → final_agent → END
```

每个节点内部是**独立的 ReAct 子图**（两层图结构）：

```text
flight_agent(state)                                    # agents/flight.py:25
  └─ invoke_react_agent(_flight_react_agent, prompt)   # base.py:19
       └─ create_react_agent 的 ReAct 循环：
            LLM 思考 → 决定调 search_flights
                        └─ langchain_tools.py:10 → flight_tool.py → AviationStack
            → 工具结果回灌 → LLM 再思考 → 输出文本
  └─ return {"flight_results": answer, "messages": [...], "llm_calls": +N}
```

### 阶段 E：事件流回前端

节点每完成一个，`runner.py:90` 的循环转一圈。全部跑完后 `runner.py:121`：

```python
state = travel_graph.get_state(config)     # 从 SQLite 读回完整快照
yield {"type": "result", **_result_from_state(thread_id, state.values)}
```

完整事件序列：

```text
start → run(1) → done(1) → run(2) → done(2) → run(3) → done(3) → run(4) → done(4) → result
```

### 阶段 F：前端消费

```text
script.js:153  reader.read() 循环
  ├─ buffer 累加 → split("\n\n") → pop() 留下半条等补全
  └─ 按 event.type 分发：
       start    → 用服务端下发的 nodes 建进度面板
       progress → updateProgress() 推进度条 / 切 chip 颜色
       result   → 存 finalResult
       error    → throw，跳到 sendMessage 的 catch

script.js:213  showResult(data.answer)     → marked.parse() 渲 markdown
script.js:211  localStorage 存 thread_id   → 下次请求带上，续接记忆
```

---

## 四、流式的四层实现

这套流式一共 4 层，每层解决一个具体问题。

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'fontFamily': 'Inter, "Segoe UI", system-ui, sans-serif',
    'background': '#1C1F24',
    'primaryColor': '#3D4F5F',
    'primaryTextColor': '#E8E6E3',
    'primaryBorderColor': '#7A91A8',
    'lineColor': '#9AABB8',
    'textColor': '#E8E6E3',
    'mainBkg': '#2A3038',
    'nodeBorder': '#7A91A8',
    'clusterBkg': '#24292F',
    'clusterBorder': '#6B7C8A',
    'titleColor': '#D4C4A8',
    'edgeLabelBackground': '#2A3038'
  }
}}%%

flowchart TB
    L1["<b>第 1 层 · 数据源</b><br/>runner.py:90<br/>travel_graph.stream(stream_mode='updates')<br/><i>每个节点跑完 yield 一次 {节点名: 状态增量}</i>"]
    L2["<b>第 2 层 · 翻译</b><br/>runner.py:56 stream_travel_agent<br/><i>转成 UI 词汇：start / progress / result / error</i>"]
    L3["<b>第 3 层 · 过网络</b><br/>routes.py:82 event_stream<br/><i>套 SSE 信封 data:{json}\\n\\n</i><br/>routes.py:99 iterate_in_threadpool<br/><i>同步生成器 → 异步，不阻塞事件循环</i>"]
    L4["<b>第 4 层 · 前端解析</b><br/>script.js:153 reader.read() + buffer 拼包<br/><i>按 \\n\\n 切，最后一段留回 buffer</i><br/>script.js:174 按 type 分发更新 DOM"]

    L1 --> L2 --> L3 --> L4

    classDef layer fill:#36424D,stroke:#8FA3B5,stroke-width:1.5px,color:#E4ECF2
    class L1,L2,L3,L4 layer
```

### 第 1 层：LangGraph 生成器 —— 数据源

```python
for update in travel_graph.stream(_initial_state(user_input), config=config, stream_mode="updates"):
```

`.stream()` 不是算完再返回，而是**每跑完一个节点就 yield 一次**：

```python
{"flight_agent": {"flight_results": "...", "llm_calls": 3}}   # 只有该节点写回的增量
```

| stream_mode | 每次 yield 的内容 |
|---|---|
| `"updates"` | `{节点名: 状态增量}` ← **本项目用的** |
| `"values"` | 每步之后的**完整** state（数据量大） |
| `"messages"` | LLM 的 token 级碎片（真逐字打字效果） |

选 `updates` 的原因：只想知道「哪个节点完了」，不需要整份 state。

### 第 2 层：`stream_travel_agent` —— 翻译成前端语言

`runner.py:56-125` 本身是个 `Iterator[dict]` 生成器，把 LangGraph 的内部事件翻译成 UI 词汇：

```python
# ① 开场：告诉前端总共几步、每步叫什么               runner.py:67
yield {"type": "start", "nodes": [{"id": ..., "label": "航班调研"}, ...], "total": 4}

# ② 手动补的第一个 running                          runner.py:78
yield {"type": "progress", "node": "flight_agent", "status": "running", "step": 1}

# ③ 循环里：done + 顺手宣布下一个 running            runner.py:100 / 111
yield {..., "status": "done", "step": step}
if step < total:
    yield {..., "node": AGENT_PIPELINE[step], "status": "running", "step": step + 1}

# ④ 收尾：完整结果                                   runner.py:122
state = travel_graph.get_state(config)
yield {"type": "result", **_result_from_state(thread_id, state.values)}
```

**为什么 ② 要手动补一个？** 注释写在 `runner.py:88-89`：`updates` 模式只在节点**结束后**才触发。不手动喊一声，第一个 agent 跑的那几十秒进度条会一直停在 0，用户以为卡死。同理 ③ 里每次 `done` 之后顺手宣布下一个 `running`。

**`AGENT_LABELS` 由服务端下发。** 进度面板的节点名和中文标签来自 `runner.py:15-20`，前端 `script.js:4` 的 `DEFAULT_NODES` 只是兜底。好处：以后在 `AGENT_PIPELINE` 里加一个 agent，前端不用改代码，进度条自动变成 5 步。

### 第 3 层：SSE 封装 —— 过网络

```python
def event_stream():                                    # routes.py:82 —— def，不是 async def
    for event in stream_travel_agent(...):
        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

return StreamingResponse(
    iterate_in_threadpool(event_stream()),             # routes.py:99
    media_type="text/event-stream",
    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
)
```

三个关键点：

1. **SSE 信封格式**：每条消息以 `data: ` 开头，以**空行**（`\n\n`）结束。`ensure_ascii=False` 保证中文标签不被转成 `\uXXXX`。
2. **`iterate_in_threadpool`**：`event_stream` 是 `def` 而非 `async def`，因为底层 `travel_graph.stream()` 是同步阻塞的（LLM 调用会占死线程）。直接在事件循环里跑会**卡住整个服务**，所以丢进线程池，逐个把 yield 搬回异步侧。
3. **`X-Accel-Buffering: no`**：告诉 Nginx 别攒着。没这行，Nginx 会缓冲整个响应，流式退化成一次性返回。

错误也走流内（`routes.py:88-91`）：HTTP 头早就发出去了，改不了状态码，只能 `yield {'type': 'error'}`。

### 第 4 层：前端手工解析

**没用 `EventSource`**，因为它只支持 GET，而这里要 POST 发 JSON body。所以手搓：

```js
const reader = response.body.getReader();
const decoder = new TextDecoder();
let buffer = "";

while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });   // ① 累加
    const chunks = buffer.split("\n\n");                 // ② 按空行切
    buffer = chunks.pop() || "";                         // ③ 最后一段可能不完整，留着

    for (const chunk of chunks) {
        for (const line of chunk.split("\n")) {
            if (!line.startsWith("data: ")) continue;
            const event = JSON.parse(line.slice(6));     // ④ 去掉 "data: "
        }
    }
}
```

**`buffer` 和 `chunks.pop()` 是整段最容易写错的地方。** TCP 不保证一次 `read()` 正好读到一条完整消息——可能读到半条，也可能一次读到三条。所以：累加进 buffer → 按 `\n\n` 切 → **最后一段扔回 buffer**（它很可能是被截断的半条），等下一轮补全。`decode(value, {stream: true})` 同理，处理 UTF-8 多字节字符被切断的情况。

收尾 `script.js:192-196` 还检查 `finalResult` 是否为空——流正常结束但没收到 `result`，说明服务端中途挂了，也要报错。

---

## 五、状态在 agent 之间怎么流动

agent 之间**不直接对话**，全靠共享 `TravelState`（`state.py:7`）交接：

| 节点 | 工具 | 读 state | 写 state |
|---|---|---|---|
| `flight_agent` | `search_flights`（AviationStack） | `user_query` | `flight_results` |
| `hotel_agent` | `search_web`（Tavily） | + `flight_results` | `hotel_results` |
| `itinerary_agent` | `search_web`（Tavily） | + `hotel_results` | `itinerary` |
| `final_agent` | 无 | 以上全部 | `messages`（最终答案） |

```python
class TravelState(TypedDict):
    messages: Annotated[list[AnyMessage], operator.add]   # ← 追加（reducer）
    user_query: str
    flight_results: str                                   # ← 覆盖
    hotel_results: str
    itinerary: str
    llm_calls: int
```

`messages` 带 `Annotated[..., operator.add]` reducer，所以是**追加**；其他字段是**覆盖**。每个节点跑完，LangGraph 自动把 state 快照写进 SQLite checkpointer。

**`thread_id` 的三重身份：**

1. LangGraph 的对话记忆键（`config = {"configurable": {"thread_id": ...}}`）
2. `runner.py:121` `get_state(config)` 的查询键
3. 前端 `localStorage` 的会话标识

带同一个 id 再次提问，SQLite 里的历史 `messages` 会被自动带上。

---

## 六、设计要点与已知取舍

### 1. 双层图，进度条只有 4 格

父图（`graph.py`）只管四步顺序交接，每个节点内部是独立的 ReAct 子图。父图 `stream_mode="updates"` 只能看到**父图节点边界**，看不到子图里 LLM 转了几圈——这就是进度条只有 4 格的原因。

### 2. 分层依赖单向

```text
frontend/routes.py   懂 HTTP / SSE / Pydantic     ─┐
                                                   ├─ 单向依赖：frontend → backend
backend/runner.py    懂 LangGraph / state         ─┘
```

`backend/` 完全不知道 FastAPI 存在。`stream_travel_agent` 是个**普通 Python 生成器**，没有任何路由装饰器——接口定义在 `routes.py:69`，路由函数再去调它。好处是可以脱离 web 直接调试：

```python
from backend.runner import stream_travel_agent
for ev in stream_travel_agent("去日本 7 天"):
    print(ev)
```

`create_router` 写成**工厂函数**而不是模块级 `router = APIRouter()`，是为了把 `templates` 对象作为参数注入（`app.py:23` 创建 → `routes.py:19` 使用），避免 `routes.py` 反向 import `app.py` 造成循环依赖。

### 3. 这是「流式进度 + 整块结果」，不是真逐字流式

`runner.py:91` 的循环里：

```python
for node_name in update:        # 只遍历 key，从没碰过 update[node_name]
```

`update` 的**值**（节点写出的 `flight_results` 等实际内容）被丢掉了，只用了 key。所以 `done` 事件里不含任何行程文字，内容全部等到最后的 `result` 事件一次性给出。

用户看到的是：进度条走完 → 结果整块出现，而不是像 ChatGPT 那样逐字蹦。

**想改真流式的两个层次：**

- **层次一（简单，性价比高）**：每步出完就给内容。改成 `for node_name, node_update in update.items()`，把增量挂到 `payload` 里一起 yield，前端就能在航班查完那一刻先贴出航班结果，不用等全部四步。
- **层次二（真逐字）**：换成 `stream_mode="messages"`（或 `["updates", "messages"]` 混合）拿 token 级输出。代价是前端要区分 token 属于哪个节点，逻辑复杂不少。

### 4. 一条死路

`run_travel_agent`（`runner.py:47`）+ `POST /api/travel`（`routes.py:24`）是非流式版本，**前端不调**，留着给 curl / `test.py` 用。

顺带一个小不一致：`backend/__init__.py` 只导出了 `run_travel_agent`，没导出 `stream_travel_agent`。`routes.py:9` 是从 `backend.runner` 直接 import 的，绕过了 `__init__.py`，所以不影响运行——纯整洁性问题。
