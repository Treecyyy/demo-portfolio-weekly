# 通用资产组合周报生成器

基于**模拟数据**的 MCP 与 AI 工作流演示项目：从程序生成的净值序列出发，完成数据清洗、指标计算、MCP 工具封装、AI 摘要与自包含 HTML 周报渲染。

> 本项目的全部产品、基准、组合、净值与权重均为程序虚构，示例报告显著标注“模拟数据，仅供技术演示”。项目为个人独立演示，不含任何真实机构名称、Logo、产品代码、内部系统名、接口地址或数据字典，也不复用任何既有内部代码与文档。

[查看示例周报 HTML 源文件](docs/index.html) · 可下载后用浏览器打开。

## 1. 能演示什么

- **可复现的模拟数据**：确定性随机种子生成 3 只虚构基金、1 条虚构基准与 1 个示例组合，覆盖约两年交易日。
- **主动注入的数据问题**：重复日期、斜杠日期格式、空净值、零净值、缺失交易日、周末记录、净值停更、乱序与空白字符，用来验证清洗规则真实生效。
- **透明口径的指标计算**：区间收益、年化收益、年化波动、最大回撤、夏普、跟踪误差、信息比率、周度收益与收益贡献。
- **MCP 工具服务**：5 个只读工具 + 1 个报告生成工具，全部基于本地模拟数据，无网络与凭证依赖。
- **AI 摘要工作流**：提示词约束模型只使用工具返回的数据、标注字段来源、不得预测收益，并强制注明模拟数据。
- **自包含 HTML 报告**：内联 CSS 与 SVG 图表，无外部脚本、字体、图片或占位图，可直接打印为 A4。

## 2. 目录结构

```
demo-portfolio-weekly/
├── config/demo_universe.json        # 虚构标的、权重、简化交易日历
├── core/
│   ├── calendar_utils.py            # 交易日与周区间工具
│   ├── metrics.py                   # 纯标准库业绩与风险指标
│   ├── data_quality.py              # 原始净值清洗与质量事项
│   └── analytics.py                 # 报告模型装配（指标 + 图表 + 质量摘要）
├── generator/generate_demo_data.py  # 模拟净值生成 + 异常注入
├── mcp_server/demo_portfolio_server.py
├── client/mcp_client_demo.py        # stdio 客户端示例
├── report/build_weekly_report.py    # HTML 周报渲染与 CLI
├── prompts/weekly_review_prompt.md  # AI 摘要提示词模板
├── tests/                           # unittest 测试用例
└── output/                          # 生成的数据与报告（运行后出现）
```

## 3. 快速开始

项目已假设存在可用的 Python 3.10+ 环境（需安装 `requirements.txt` 中的 `fastmcp`）。以下命令在项目根目录执行，`python` 指代已激活的虚拟环境解释器。

```powershell
# 1) 生成模拟数据（含注入异常）
python -m generator.generate_demo_data

# 2) 生成周报（默认使用数据最新交易日）
python -m report.build_weekly_report
# 也可指定截止日
python -m report.build_weekly_report --week-ending 2026-12-25

# 3) 运行测试
python -m unittest discover -s tests -v

# 4) 通过 MCP 客户端走一遍工具调用
python -m client.mcp_client_demo
```

输出：

- `output/data/raw_nav.csv`：模拟原始净值（长表，含人为异常）
- `output/data/dataset_manifest.json`：生成参数与注入异常清单
- `output/reports/portfolio_weekly_<截止日>.html`：自包含周报
- `output/reports/../data/portfolio_weekly_<截止日>_summary.json`：供 AI 或下游系统复用的报告摘要

## 4. 数据模型

`raw_nav.csv` 字段全部为自定义命名，与任何真实接口无关：

| 字段 | 说明 |
| --- | --- |
| `instrument_code` | 虚构代码，如 `DEMO-FUND-A` |
| `instrument_name` | 虚构名称，如 `示例基金 A（Demo Fund A）` |
| `instrument_type` | `product` 或 `benchmark` |
| `trade_date` | 交易日，部分行故意使用 `2026/11/12` 格式 |
| `nav` | 净值，部分行故意留空、为 0 或带空格 |
| `currency` | 固定 `CNY` |

注入异常明细会写入 `dataset_manifest.json`，便于核对“检测到的”与“人为放入的”是否一一对应：

| 标的 | 异常类型 | 预期处理 |
| --- | --- | --- |
| DEMO-FUND-A | 同一交易日两条记录、日期用斜杠格式 | 解析日期、保留最后一条 |
| DEMO-FUND-A | 某日净值为 0 | 剔除并记为错误 |
| DEMO-FUND-B | 删除一个交易日的记录 | ≤5 日缺口用前值填充 |
| DEMO-FUND-B | 某日净值为空 | 剔除并记为错误 |
| DEMO-FUND-C | 周六记录 | 按非交易日剔除 |
| DEMO-FUND-C | 连续 4 个交易日净值不变 | 记录停更提示 |
| DEMO-FUND-C | 旧日期记录被追加到文件末尾、净值含空格 | 重新排序并计数 |

## 5. 指标口径

| 指标 | 口径 |
| --- | --- |
| 区间收益 | 期末净值 / 期初净值 − 1，取区间内最后有效观测 |
| 年化收益 | 累计增长按 252 个交易日折算 |
| 年化波动 | 近一年日收益样本标准差 × √252 |
| 最大回撤 | 历史峰值回撤的最小值，报告全历史 |
| 夏普比率 | 近一年日超额收益均值 / 标准差 × √252，无风险利率默认 1.5% |
| 跟踪误差 | 日超额收益标准差 × √252 |
| 信息比率 | (日超额收益均值 / 标准差) × √252 |
| 组合净值 | 固定权重合成，各产品基期归一后加权，不做再平衡 |
| 周度收益 | 以 ISO 周聚合，以上一周最后一个有效净值为基期 |

缺失值策略：重复日期保留最后一条；非交易日剔除；空值、零值、负值按无效观测剔除；缺口不超过 5 个交易日时用前值填充，整段超过 5 个交易日则不做任何填充并按缺失披露。

## 6. MCP 工具

服务名：`demo-portfolio-service`，入口 `mcp_server/demo_portfolio_server.py`，仅读取本地文件。

| 工具 | 参数 | 用途 |
| --- | --- | --- |
| `list_demo_instruments` | — | 组合、产品、权重、基准与数据区间 |
| `get_nav_series` | `instrument_code`、`start_date?`、`end_date?` | 指定标的净值序列，含清洗提示 |
| `get_weekly_performance` | `week_ending?` | 组合/产品/基准周度与风险指标、收益贡献、自动摘要 |
| `get_data_quality_report` | `week_ending?` | 数据异常、处理说明与覆盖率 |
| `generate_weekly_report` | `week_ending?` | 生成 HTML 并返回路径与摘要 |

注册示例见 `mcp_config.example.json`，把其中路径替换为本机绝对路径即可。客户端演示使用 FastMCP 的 `PythonStdioTransport`，与真实客户端行为一致。

## 7. AI 工作流

1. 运行生成器，得到带异常的模拟数据。
2. AI 助手按 `prompts/weekly_review_prompt.md` 依次调用：`list_demo_instruments` → `get_weekly_performance` → `get_data_quality_report` → `generate_weekly_report`。
3. 模型只能基于工具返回数据撰写摘要：每个结论标注来源字段，不引用外部行情，不预测收益，不补全缺失值。
4. 报告页面的“自动摘要”来自确定性规则模板，仅作为 AI 解读的事实起点。

提示词的硬性约束：

- 摘要开头必须写“模拟数据，仅供技术演示”。
- 不得出现真实机构名、真实产品代码、真实指数名或收益承诺。
- 数据质量问题必须逐条列出，不得省略错误级事项。
- 任何字段缺失时输出“—”，不得用 0 或推测值替代。

## 8. 测试

```powershell
python -m unittest discover -s tests -v
```

覆盖场景：

- **收益计算**：区间收益、年化折算、波动、最大回撤、夏普、周度聚合、组合加权与归一化、跟踪误差。
- **缺失值**：空值、零值、负值剔除；短缺口填充；长缺口不填充；覆盖率阈值告警。
- **日期异常**：重复日期、斜杠格式、非法日期、周末记录、乱序记录、净值停更。
- **端到端**：生成数据 → 清洗 → 指标 → HTML；校验报告包含模拟数据标识、无外链资源、无 `NaN`、不出现本地项目路径和测试临时路径。

## 9. 合规与边界

- 本项目为个人技术演示，与任何机构的正式产品或内部系统无关。
- 所有名称、代码、净值、基准、权重与指标均由程序生成，不代表任何真实产品。
- 报告与摘要均标注“模拟数据，仅供技术演示”，不构成投资建议或收益承诺。
- 不包含也不依赖任何内部接口地址、凭证、数据字典或内部文档；如需接入真实数据，请自行评估合规与授权要求。
