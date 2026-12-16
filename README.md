# KG-GA · GitHub 项目考古学家

**从用户遇到的故障，追到 GitHub 上的改动，再判断当前环境是否包含修复。**

> 学生已经退出直播课堂，后台为什么还在取题？我们线上用的版本修过这个问题吗？生产环境暂时不能动，该怎么验证？

KG-GA 会结合项目历史，查找相关 Issue、PR、合入提交、源码、测试和发布标签。用户只需描述现象、环境和限制。上面的案例可以从直播课堂第 13 轮开始看，再跳到第 81 轮，检查后来撤回的计划和试验环境的升级是否影响了结论。

**[下载离线 Demo](https://github.com/NashKnight/KG-GA/raw/refs/heads/main/demo.html)** · [架构与图谱](#架构与图谱) · [现场对话](#现场对话) · [实验结果](#实验结果) · [复核与重建](#复核与重建)

下载后在浏览器打开 `demo.html` 即可回放，无需安装依赖或配置模型。打开 GitHub 原始资料需要网络。

## 架构与图谱

![KG、GA 和 KG-GA 的查询流程与架构对比](assets/architecture.png)

KG 提供结构化查询，GA 负责理解问题、规划步骤和组织回答。KG-GA 将图谱工具注册到 GenericAgent 的原生循环。模型可以按需查询和写入项目记录，涉及上游改动时再查仓库。

### 一张知识图谱，两大类节点

![项目记录通过检索和引用关系连接到 GitHub 仓库、PR、提交、测试与发布版本](assets/knowledge-graph.png)

- **项目节点**保存需求、分支、环境、决定与撤回。GA 从 L1 记忆索引找到图谱工具，按需把相关原话读入工作上下文。每个会话的项目事实单独保存在本地 SQLite 数据库中。
- **仓库节点**连接 Issue、PR、提交、文件和版本。系统通过 Git 标签是否包含提交核对修复边界。公开快照可以跨会话复用，现场对话需要新资料时可查询 GitHub 并更新记录。
- **检索和引用关系**通过项目名、对话轮次、仓库名和资料 ID，将用户决定与查到的依据关联起来。图中蓝色方框可回看原话，绿色圆角节点可打开仓库资料。

### 降低查证成本

GA 逐项查资料时，模型可能需要反复阅读上下文并决定下一步查什么。KG-GA 可以先按项目和时间定位有效限制，再从已找到的 Issue 或 PR 出发，一次取回相关提交、文件与标签。这样可以减少工具调用、模型往返和重复输入。建图和更新也有成本，实验未测算实际费用。

## 三个开发场景

| 应用 | 用户遇到的事 | 上游仓库 |
| --- | --- | --- |
| 直播课堂 | 退出后仍在取题、巴西倒计时空白、折叠练习乱序、澳洲课程跨年错位。公开课前如何隔离验证？ | Jinja、Babel、Python-Markdown |
| 跨境记账 App | 法国小票空格、严格解析末尾零、取消导出后连接未释放、澳洲周报错位。哪些服务需要升级？ | Babel、Jinja |
| 多语言文档站 | 空语言头、同名函数采词、示例嵌套顺序、地区标识回退。网页、翻译机和旧设备如何独立发布？ | Babel、Python-Markdown |

## 查看 Demo

下载 [demo.html](demo.html) 后直接用浏览器打开，可离线查看架构、三个 81 轮单项目回放、一个 243 轮混合回放及限次对照表。选择项目和问题后可在 KG-GA（有图）和 GA（无图）之间切换，拖动进度条查看当时已出现的项目与仓库关系。每个项目有独立的 81 轮时间线，切换项目会保留进度。点击提交编号可打开 GitHub。默认每题最多执行 5 次工具，切换到 10 次时，查证回答、图谱与结果表同步更新。

[混合会话](http://127.0.0.1:8793/demo.html#app-4-37)可以从下拉框选择任一查证问题，或直接跳到第 241–243 轮的三次复核。图谱默认聚焦本轮项目，可切换到全部项目。

## 现场对话

现场对话需要本地服务。在仓库根目录使用 Python 3.10–3.13 执行以下命令。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n third_party/GenericAgent/mykey_template.py third_party/GenericAgent/mykey.py
```

在本机的 `mykey.py` 中按模板配置可用模型。已有配置可以直接使用。然后运行 `python -m kgga.live`，打开 [现场对话](http://127.0.0.1:8793/demo.html#live)。可用 `PORT` 更换端口。例如可直接打开 [直播课堂综合验证](http://127.0.0.1:8793/demo.html#task-13)、[跨境记账综合排查](http://127.0.0.1:8793/demo.html#task-14) 或 [文档站拆分发布](http://127.0.0.1:8793/demo.html#task-15)。终端入口为 `python -m kgga.cli --session demo`。

服务只监听本机。现场问答会发送到配置的模型服务，联网更新会访问 GitHub。请勿在演示中输入密钥或敏感项目内容。

## 实验结果

使用 `gpt-6.3-astra`，两组共享相同的文字笔记和 GitHub 快照。每档包含 15 次单项目查证和 15 次混合查证。下表只统计查证阶段。

| 每题工具上限 | 配置 | 单项目 | 混合会话 | 完整证据链正确率 | 工具执行次数 | 模型轮数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 5 次 | **KG-GA** | 24/24 | 24/24 | **48/48（100%）** | **101** | **128** |
| 5 次 | GA | 18/24 | 20/24 | 38/48（79.2%） | 150 | 178 |
| 10 次 | **KG-GA** | 24/24 | 24/24 | **48/48（100%）** | **107** | **114** |
| 10 次 | GA | 24/24 | 24/24 | 48/48（100%） | 235 | 200 |

每题最多执行 5 次工具时，GA 的漏项主要集中在首个包含修复的版本。放宽到 10 次后，两组正确率持平。相同问题在两种会话里各测一次，48 条证据链包含重复复核。结果只反映这批模拟任务，不能单独归因于长期记忆。

## 代码结构

| 路径 | 职责 |
| --- | --- |
| `assets/` | 从 Demo 直接导出的架构对比图与知识图谱定义图 |
| `demo.html`、`web/` | 单文件演示、页面模板与图谱视图 |
| `kgga/` | 通过 `python -m kgga.live` 启动网页服务，`python -m kgga.cli` 进入命令行，`python -m kgga.publish` 重建演示 |
| `kgga/agent/` | 在 GenericAgent 原生循环注册图谱工具，按会话隔离工作目录与记忆 |
| `kgga/graph/` | SQLite 会话记忆、项目决定、时间线、共享仓库图谱与项目关联 |
| `kgga/sources/` | 公开资料检索、历史快照、标签差集、文件共同变更与 Issue 版本追溯 |
| `data/` | 公开资料与 Git 快照，包含 GitHub Issue、PR 正文摘录、标签可达性和变更文件清单 |
| `benchmark/apps/` | `story.txt` 模拟用户消息、`run.py` 两组实测、`score.py` 独立核验、`results-5.json` 和 `results.json` 存放两档查证回答与工具记录，`replies.py` 和 `replies.json` 生成并保存共用回复 |
| `benchmark/apps/mixed.py`、`mixed_score.py` | 交错排列、重建记忆、独立实测与计分。`mixed.json` 保存两档查证结果，`mixed-replies.json` 保存混排普通回复 |
| `tests/` | 会话、工具、仓库查询、评测与页面回归测试 |
| `third_party/GenericAgent/` | [GenericAgent](https://github.com/lsdefine/GenericAgent) 源码，含工作目录隔离和工具扩展适配。KG-GA 直接加载这一份 GA |
| `third_party/code-archaeology/` | [Code Archaeology](https://github.com/Prabodh-dev/code-archaeology/tree/e02609dabca518146b6bd271c97ebe79b241b197) 的后端与共享代码，供仓库节点和关系设计参考。演示运行时无需启动该服务 |

## 复核与重建

在仓库根目录运行。评分、构建和离线回放只需 Python 标准库，单元测试需要上述依赖。

```bash
python -m benchmark.apps.score
KGGA_TOOL_BUDGET=5 python -m benchmark.apps.score
python -m benchmark.apps.mixed_score
python -m kgga.publish
python -m kgga.cli --replay
python -m unittest discover -s tests
```

页面测试可选。安装 Node.js 20+ 后执行 `npm install --no-save --package-lock=false jsdom@24`，再运行 `node tests/test_page.cjs`。

**重新调用模型**会消耗 API 额度。运行器在 `benchmark/work/` 断点续跑。更换模型、修改脚本或从头测量前，先将该目录移到本地归档目录。两档实验复用同一批记忆快照，彼此独立生成查证回答。

```bash
python -m benchmark.apps.run
KGGA_TOOL_BUDGET=5 python -m benchmark.apps.run
python -m benchmark.apps.replies
python -m benchmark.apps.mixed
python -m benchmark.apps.replies --mixed
python -m kgga.publish
```

## 评测范围

三条独立时间线各有 81 条模拟用户消息。第 13、27、40、54、81 轮分别进行 GitHub 查证。每档上限有 15 题 × 2 种配置，共 30 份查证回答。其余 76 条消息分批交给 GA 整理记忆。页面中的普通回复由 GA 根据本项目截至当轮的用户原话逐条另行生成，跨配置共用，未传给查证模型，也不参与评分。

单项目模式下，每个项目有独立数据库和 GA 工作目录。每次查证仅提供截至该轮的历史。两组共享同一项目的 GA 文字笔记和 GitHub 快照，各自保留先前对该项目的回答。GA 可用文字记忆和原始资料查询工具。KG-GA 还可按时间查询项目事实，沿仓库关系查证历史。每题工具执行上限分别为 5 次和 10 次，模型调用上限均为 12 轮。被拒绝的工具请求不计入执行次数。

**混合会话**使用相同的 243 条用户消息和 15 个问题。以 208 为随机种子，在各阶段打乱项目间的消息顺序，保留项目内部的先后顺序。每条消息附项目名，测试能否找回对应项目的环境、需求和变更，不测试猜测项目归属。

两组从同一条混排记录重新构建记忆，使用相同的文字笔记和 GitHub 快照。每次查证按当时的混排历史恢复 GA。每阶段末的三题共用此前阶段的查证回答，同阶段的三题互不提供答案。228 条普通回复按混排历史另行生成，两组共用，不进入查证评分。总计按单项目和混合会话两次独立作答汇总，同一题在两种会话中各计一次。

每个项目的前四次查证各核对一条证据链，末轮按更新后的环境重查全部四条。每组在两种会话中各核对 24 条，共 48 条，含重复复核。同一仓库可以有多个问题，按仓库、PR 和目标 Issue 对齐。完整命中要求仓库、Issue、PR、合入提交、修改源码、同次修改的测试、首次包含标签、环境对应标签和包含判断全部正确。环境标签根据用户指定的截止日期推算，未连接生产机器。每个项目的工具执行次数和模型轮数分别对 5 题求和，延迟取 5 题答题耗时的中位数。总计累加 30 次查证的工具执行次数和模型轮数。耗时包括模型和工具等待，不含记忆整理和普通回复。各档仅测一次，服务负载会影响延迟。5 次上限实验有部分时段与普通回复生成并行，延迟只作参考。结果不代表实际运行过上游测试，也不衡量所有文字建议的准确性。

`history/`、`docs/`、`live_sessions/`、`benchmark/work/` 和模型私有配置只保留在本地。构建和回放无需这些文件。
