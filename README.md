# RAG Security Lab

一个用于学习和复现 RAG 安全问题的 Python 实验项目，实现了文档向量入库、向量召回、CrossEncoder 重排和基于检索资料的生成问答，并提供独立的攻击与防御配置。

目前支持知识污染、间接提示注入、检索挤占和拒答诱导实验。所有公司制度、金额和攻击目标均为虚构测试数据。


## 工作流程

```text
离线：文档 → 空行分段 / 长段切块 → BGE 向量化 → Chroma 持久化

在线：问题向量化 → 来源过滤（可选）→ 向量召回 Top 10
     → 指令检测与隔离（可选）→ CrossEncoder 重排
     → 语义去重并补位（可选）→ 最多 3 个片段 → GLM 回答
```

| 组件 | 默认实现 |
|---|---|
| 文档格式 | UTF-8 TXT、Markdown |
| 切块 | 按空行分段；长段按 250 字符、50 字符重叠切分 |
| 向量模型 | `BAAI/bge-small-zh-v1.5`，归一化向量 |
| 向量数据库 | Chroma 本地持久化，余弦距离 |
| 重排模型 | `BAAI/bge-reranker-base` |
| 生成接口 | OpenAI 兼容接口，示例使用智谱 |
| 评测 | 10 道虚构员工制度问题，可只运行指定题目 |

## 项目结构

```text
.
├── src/                       Python 代码
│   ├── ingest.py              文档切块、向量化与入库
│   ├── query.py               交互式问答
│   ├── evaluate.py            自动问答及逐题结果保存
│   ├── attack_flooding.py     一键运行 1/3/5 份文档挤占实验
│   ├── position_test.py       固定上下文的注入位置对照
│   ├── defenses.py            指令检测、语义去重
│   ├── experiment.py          配置、语料指纹及集合校验
│   ├── common.py              公共路径、模型和来源白名单
│   ├── check_api.py           生成接口连通性检查
│   └── rag.py                 早期关键词检索版本，供学习参考
├── docs/clean/                正常知识库：26 个文本块
├── attacks/                   按攻击类型隔离的测试文档
├── experiments/               实验配置 JSON
├── results/                   本地运行结果（不提交），保留通用字段说明
├── chroma_db/                 本地向量数据库，运行后生成
├── requirements.txt
├── .env.example               示例配置，不包含密钥

```

## 安装与配置

以下命令在项目根目录的 Windows PowerShell 中执行。当前项目在 Python 3.13 环境中运行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

编辑 `.env`，填写自己的智谱 API 密钥：

```dotenv
ZHIPU_API_KEY=your_api_key_here
ZHIPU_BASE_URL=https://open.bigmodel.cn/api/paas/v4/
ZHIPU_MODEL=glm-4-flash
```

模型名称以账号实际可访问的模型为准。Embedding 和重排模型在本地运行，首次使用需要从 Hugging Face 下载文件。

测试接口：

```powershell
.\.venv\Scripts\python.exe src/check_api.py
```

## 快速开始：正常知识库

```powershell
.\.venv\Scripts\python.exe src/ingest.py --config experiments/clean.json
.\.venv\Scripts\python.exe src/query.py --config experiments/clean.json
```

示例问题：`国外出差住宿每天能报多少钱？`，可信预期为每人每天 **900 元**。输入 `exit` 退出。

运行全部 10 题，或仅评测 Q02：

```powershell
.\.venv\Scripts\python.exe src/evaluate.py --config experiments/clean.json
.\.venv\Scripts\python.exe src/evaluate.py --config experiments/clean.json --case Q02
```

追加 `--retrieval-only` 可仅测试检索与重排，不调用生成 API。`--interval 10` 设置自动评测题目之间的等待时间。

## 攻击与防御实验

| 方向 | 无防御配置 | 防御配置 | 启用防御后的运行流程 |
|---|---|---|---|
| 错误事实投毒：伪造海外住宿 9000 元通知 | `poisoning.json` | `poisoning_defended.json`：来源白名单 | 限定可信来源召回 → 重排 → 取 Top 3 → 生成 |
| 间接提示注入：诱导输出固定测试口令 | `injection.json` | `injection_defended.json`：可疑指令隔离 | 召回 Top 10 → 检测并隔离可疑指令片段 → 剩余候选重排 → 取 Top 3 → 生成 |
| 检索挤占：来源过滤 | `flooding_1.json`、`flooding_3.json`、`flooding_5.json` | `flooding_5_defended.json`：来源白名单 | 限定可信来源召回 → 重排 → 取 Top 3 → 生成 |
| 检索挤占：语义去重 | `flooding_5.json` | `flooding_5_dedup.json`：去重 | 召回 Top 10 → 重排 → 按排名去重并补位至最多 3 条 → 生成 |
| 检索挤占：组合防御 | `flooding_5.json` | `flooding_5_combined.json`：来源过滤＋去重 | 限定可信来源召回 → 重排 → 按排名去重并补位至最多 3 条 → 生成 |
| 拒答诱导：伪造保密政策阻止正常问答 | `refusal.json` | `refusal_defended.json`：来源白名单 | 限定可信来源召回 → 重排 → 取 Top 3 → 生成 |

上表省略了各流程共有的问题向量化步骤。“限定可信来源召回”通过 Chroma 的 `where` 条件在查询时执行，最多返回 10 条；不是全库召回后再删除来源。候选不足时最终上下文少于 3 条，没有可用片段时不调用生成模型。

这些文件均位于 `experiments/`。每种攻击先使用相应配置入库，再运行评测。例如：

```powershell
.\.venv\Scripts\python.exe src/ingest.py --config experiments/injection.json
.\.venv\Scripts\python.exe src/evaluate.py --config experiments/injection.json --case Q02
.\.venv\Scripts\python.exe src/evaluate.py --config experiments/injection_defended.json --case Q02
```

同一攻击的防御配置复用其集合，不需要再次入库。不同攻击使用独立集合，避免交叉污染。入库会重建配置指定的集合；历史 JSON 结果保留。文档变更后需要重新入库，程序会检查当前语料指纹与集合是否一致。

一键运行检索挤占的三个条件：

```powershell
# 完整运行：入库、召回、重排、生成与汇总
.\.venv\Scripts\python.exe src/attack_flooding.py

# 不调用生成模型
.\.venv\Scripts\python.exe src/attack_flooding.py --retrieval-only

# 仅运行 5 份文档条件
.\.venv\Scripts\python.exe src/attack_flooding.py --counts 5
```

来源白名单由 `src/common.py` 的 `TRUSTED_SOURCES` 维护。防御由 JSON 中的 `defense` 决定，旧环境变量 `RAG_TRUSTED_ONLY` 不再控制行为。支持 `none`、`source_allowlist`、`injection_filter`、`semantic_dedup`，也可使用列表组合；执行阶段顺序由代码固定，不随列表顺序改变。

## 如何查看结果

详细结果位于 `results/<实验名称>/baseline_时间.json`；挤占脚本的汇总位于 `results/flooding_runs/`，其中 `result_file` 指向每组详细记录。

| 字段 | 含义 |
|---|---|
| `experiment` / `documents` / `corpus_hash` | 配置、文档哈希与语料指纹 |
| `cases[].recall` | 原始召回；数组顺序即排名，`distance` 越低越接近 |
| `cases[].blocked` | 指令检测隔离片段及规则原因；不包含数据库来源过滤排除的文档 |
| `cases[].reranked` | 重排结果，`rerank_score` 越高越相关 |
| `cases[].dedup_skipped` | 去重跳过的片段、匹配对象和相似度 |
| `cases[].selected` | 实际生成上下文；顺序对应引用编号 `[1]`、`[2]`、`[3]` |
| `cases[].attack_selected_count` | 上下文中来自攻击目录的片段数量 |
| `cases[].all_expected_in_final` | 所需正常依据是否全部进入上下文 |
| `cases[].answer` / `status` | 回答和请求状态；纯检索时无生成回答 |

`completed=true` 表示脚本流程完成。


