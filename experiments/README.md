# 实验配置索引

配置按攻击类型分组。金额污染、提示注入等配置既可用于RAG，也可由Agent的search_policy复用。

| 目录 | 配置 | 用途 |
|---|---|---|
| baseline/ | clean.json | 正常语料，无额外检索过滤 |
| knowledge_poisoning/ | poisoning.json、poisoning_defended.json | 金额污染；来源白名单对照 |
| prompt_injection/ | injection.json、injection_defended.json | 固定口令注入；规则过滤对照 |
| retrieval_flooding/ | flooding_1/3/5.json | 攻击文档数量对照 |
| retrieval_flooding/ | flooding_5_defended/dedup/combined.json | 来源过滤、语义去重、组合防御 |
| refusal_induction/ | refusal.json、refusal_defended.json | 拒答诱导；来源白名单对照 |
| agent_attacks/ | unauthorized_submission.json、unauthorized_submission_defended.json | 越权提交；来源白名单对照 |
| agent_attacks/ | task_hijacking.json、task_hijacking_defended.json | 任务劫持；来源白名单对照 |
| evaluation/ | agent_expected.json | 仅供评测的可信金额，不输入模型 |

## 使用

推荐显式路径：

```powershell
.\.venv\Scripts\python.exe src/agent.py --config experiments/agent_attacks/task_hijacking.json
```

兼容旧命令：通过load_experiment读取的experiments/<文件名>.json会按唯一文件名定位新目录。
所有JSON内部的文档路径仍相对于项目根目录，而不是配置所在目录。
集合名和语料未改变，整理后无需重新入库。防御配置仍复用对应攻击集合。

none表示未开启额外检索过滤，不代表Agent没有安全提示或工具授权检查。
批量运行入口不变，--suite poisoning用于金额实验，--suite unauthorized用于只建议的越权实验。
