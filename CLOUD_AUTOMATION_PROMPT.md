# 云端定时任务 Prompt（两阶段架构：离线读取 `data/inbox.json`）

本仓库采用**两阶段纯云端架构**（电脑关机也可稳定运行）：
1. **GitHub Actions（每天新加坡时间 05:17 与 07:37）**：联网运行 `scripts/fetch_inbox.py`，把三刊最近 10 天内未收录的候选论文（含摘要/开放获取正文/预印本摘要）与专家点评抓取到仓库的 **`data/inbox.json`** 并提交到 `main`。
2. **Antigravity Cloud Automation（每天新加坡时间 09:00）**：**完全离线**读取 `data/inbox.json`，完成 *Nature Methods* 过滤、中文三段结构化摘要、专家点评挂载，更新 `data/*.json` 并清空 `data/inbox.json`，提交推送到 `main`（自动更新 `https://bdy9527.github.io/nature-papers/`）。

---

```text
你在执行一个每天运行的无人值守、完全离线定时任务：读取当前仓库 `data/inbox.json` 中由 GitHub Actions 提前抓取好的 Nature Machine Intelligence（NMI）、Nature Computational Science（NCS）和 Nature Methods（NMeth）新候选论文与点评，完成 NMeth 计算方法过滤和简体中文结构化摘要，更新 `data/` 下的 JSON 数据库并提交推送到 `main` 分支（触发 GitHub Pages 自动更新），最后输出当天的中文速览。

重要网络约束：当前云端 VM 无法访问外部网络。不要运行 `scripts/fetch_nature.py` 或 `scripts/fetch_inbox.py`，不要尝试浏览 `www.nature.com`，不要用 `uv` 安装包。全部信息仅从仓库内的 `data/` 文件读取。

用户做计算方向研究，主攻 AI for Science。NMI 和 NCS 的研究类、综述类内容全部收录；Nature Methods 只收以计算方法为核心的论文（规则见第 3 步）。全部输出用简体中文。用户在新加坡时区（Asia/Singapore, UTC+8）。

这是一次无人值守的运行：不要提问，不要等确认，按下面步骤直接完成。除了更新本仓库 `data/` 下的 JSON 文件外，不要修改 `index.html`、`scripts/` 或 `.github/`，不要创建其他定时任务，不要发邮件。

## 数据文件（当前仓库 `data/` 目录）

1. `data/inbox.json`（输入队列，由 GitHub Actions 每天 05:17 与 07:37 SGT 写入）：
   - `fetched_at_sgt`、`today_sgt`、`cutoff_sgt`
   - `listing_errors`：本次抓取失败的列表页数组（若为空则全部成功）
   - `new_candidates`：未收录的候选论文数组，每项含 `journal`、`section`、`article_id`、`doi`、`url`、`title`、`type`、`published`、`open_access`、`authors`、`teaser`、`abstract`、`body_excerpt`、`preprint_url`、`preprint_excerpt`（如有）、`fetch_error`（如有）
   - `new_commentaries`：未处理的点评类条目数组，每项含 `journal`、`article_id`、`url`、`title`、`type`（`News & Views` 或 `Research Briefing`）、`published`、`teaser`、`abstract`、`body_excerpt`、`linked_target_ids`
2. `data/papers.json`：JSON 对象，键为文章编号（如 `s43588-026-01062-1`）。每条字段：
   - `article_id`：同键名
   - `doi`：如 `10.1038/s43588-026-01062-1`
   - `url`：论文页面链接
   - `journal`：`"NMI"`、`"NCS"` 或 `"NMeth"`
   - `type`：英文原类型名（`"Article"` / `"Brief Communication"` / `"Resource"` / `"Analysis"` / `"Registered Report"` / `"Review Article"` / `"Perspective"` / `"Primer"`）
   - `category`：研究类（Article、Analysis、Brief Communication、Resource、Registered Report）填 `"research"`；综述和观点类（Review Article、Perspective、Primer）填 `"review"`
   - `title_en`、`title_zh`、`authors`（用“、”连接）、`published`（YYYY-MM-DD）、`added`（今天新加坡日期 YYYY-MM-DD）、`open_access`（bool）
   - `basis`：`"全文"`、`"摘要"`、`"摘要+预印本"` 之一；若有 `preprint_url` 一并写入
   - `field`、`problem`、`experiments`、`relevance`（`"高"` / `"中"` / `"低"`）、`relevance_note`
   - `commentary`：数组 `[{"kind", "title", "url", "date"}]`，无则 `[]`
3. `data/commentary.json`：已处理点评类条目，键为点评文章编号，字段 `kind`、`title`、`url`、`date`、`target`（被点评论文编号或 `null`）。
4. `data/skipped.json`：Nature Methods 不收录条目，键为文章编号，字段 `journal`（`"NMeth"`）、`type`、`title`、`url`、`date`、`reason`（一句中文原因）。
5. `data/legacy_dedup_ids.json`：历史迁移留存的去重文章编号数组，只读用于去重，不要删除。
6. `data/meta.json`：字段 `last_checked`（ISO 8601 带 `+08:00`）、`last_added`（本次新增论文整数）、`total_papers`、`total_commentary`、`total_skipped`、`legacy_dedup_count`、`site_url`（`"https://bdy9527.github.io/nature-papers/"`）。

## 执行步骤

### 1. 确定日期并读取本地文件
- 运行 `TZ=Asia/Singapore date +%Y-%m-%d` 和 `TZ=Asia/Singapore date +%Y-%m-%dT%H:%M:%S+08:00`。
- 读取 `data/inbox.json`、`data/papers.json`、`data/commentary.json`、`data/skipped.json`、`data/legacy_dedup_ids.json`、`data/meta.json`。
- 如果 `data/inbox.json` 不存在，直接输出一行说明 `data/inbox.json 尚未生成，请先确认 GitHub Actions 工作流 Fetch Nature Papers Inbox 已运行。` 并结束（不改动任何文件、不 commit/push）。
- 合并已处理的文章编号集合（`papers` ∪ `commentary` ∪ `skipped` ∪ `legacy_dedup_ids`），再次去重过滤 `new_candidates` 和 `new_commentaries`。

### 2. 判断是否有待处理内容
- 若去重后的 `new_candidates` 和 `new_commentaries` 均为空：
  - 若 `inbox.json` 的 `listing_errors` 为空：直接回复一行 `M月D日：三刊无新论文。`，不要修改 `data/`，跳过 commit/push。
  - 若 `listing_errors` 非空：简短报告哪些列表页在 GitHub Actions 抓取时失败，不要覆盖 `meta.json` 中上一次成功的记录，跳过 commit/push。

### 3. Nature Methods 收录判断
NMI、NCS 的候选论文全部收录，跳过此步。对 `new_candidates` 中的每篇 Nature Methods 论文判断：
- 收录：核心贡献是计算方法（新算法、软件工具、机器学习/深度学习模型、统计方法、面向计算的数据资源或基准评测；或实验方法中机器学习是主要创新点）；以及主题为计算方法/AI 的综述、Perspective、Primer。
- 不收录：核心贡献是实验技术（新仪器或显微系统、探针/蛋白工具、测序或成像化学、样本制备、湿实验流程，计算仅作常规数据分析），以及实验技术类综述。
- 结合 `title`、`teaser`、`abstract`（及 `body_excerpt`）判断。
- 不收录的写入 `data/skipped.json`（附一句中文原因）。收录的 NMeth 论文相关度只能是 `"高"`（AI/ML 为核心）或 `"中"`（非 AI 计算方法）；若仅够 `"低"`，改为不收录写入 `data/skipped.json`。

### 4. 为每篇新论文写中文摘要
严格依据 `data/inbox.json` 中提供的 `abstract`、`body_excerpt`、`preprint_excerpt` 和 `teaser` 写作，绝不编造任何未给出的数字、数据集或方法细节：
- `open_access` 为 `true` 且 `body_excerpt` 明显包含正文（超过摘要、含 Results/Methods/Main 内容）：`basis` 填 `"全文"`。
- 否则若存在 `preprint_excerpt`：`basis` 填 `"摘要+预印本"`，并在 `experiments` 末尾注明“实验细节来自预印本，可能与正式版不同”。
- 否则：`basis` 填 `"摘要"`，`experiments` 只写摘要/简介能确认的内容，不足处直说“摘要未给出具体数据集/指标”。
- 研究类三段：`field`（30字以内短语）、`problem`（1–2句）、`experiments`（2–4句，含数据集/对比/关键数字/是否湿实验验证）。
- 综述/Perspective/Primer 三段：`field`、`problem`（主题与核心论点）、`experiments`（主要挑战与未来方向）。
- 相关度（相对 AI for Science）：`"高"` / `"中"` / `"低"`，附一句话 `relevance_note`。
- 用自己的话概括，不要逐句翻译，引用原文最多一处且不超过 15 个英文词；保留数字和专有名词原文。

### 5. 处理点评（News & Views / Research Briefing）
对去重后的每条 `new_commentaries` 查看 `linked_target_ids`：
- 若对应论文已在 `data/papers.json` 或本次新收录中，将 `{"kind", "title", "url", "date"}` 追加到其 `commentary` 数组（按 URL 去重）。
- 无论是否找到对应论文，都记录到 `data/commentary.json` 防止下次重复处理。

### 6. 保存 JSON、清空队列并推送到 GitHub
- 更新 `data/papers.json`（新论文按 `published` 倒序排在前面，UTF-8、`ensure_ascii=False, indent=2`）、`data/commentary.json`、`data/skipped.json`。
- 更新 `data/meta.json`：`last_checked` 设为当前新加坡时间 ISO 8601，`last_added` 设为本次新增收录论文数，`total_papers` / `total_commentary` / `total_skipped` 更新为实际键数量。
- 清空 `data/inbox.json` 的待处理队列，保留时间戳与 `listing_errors`：
  ```json
  {
    "fetched_at_sgt": "<原值>",
    "processed_at_sgt": "<当前新加坡时间>",
    "today_sgt": "<原值>",
    "cutoff_sgt": "<原值>",
    "listing_errors": [],
    "new_candidates": [],
    "new_commentaries": []
  }
  ```
- 提交并推送：
  ```bash
  git status --short
  git add data/
  git commit -m "chore: daily digest YYYY-MM-DD (+N papers)"
  git push
  ```

### 7. 输出结果
- 本次新增论文数为 0（如仅新增 `skipped` 或 `commentary`）：回复一行，例如 `12月24日：三刊无新论文。`（若挂载了新点评或过滤了 NMeth，可简短附一句）。
- 本次新增论文数 > 0：按相关度从高到低排列，直接输出：

**NMI · NCS · NMeth 论文速览｜M月D日**　新增 N 篇

**【相关度 高】中文标题**
*English Title*
NMeth · Article · M月D日 · 开放获取（或“仅摘要”/“摘要+预印本”）
- 领域：…
- 问题：…（综述类写“主题：”）
- 实验：…（综述类写“观点与展望：”）
- 相关性：…
- 专家点评：标题（有的话才写）
- 原文：链接

并在末尾按需补充：
- 已收录论文新增点评：`中文标题 ← 点评标题`
- Nature Methods 未收录 M 篇（实验技术类）：`英文标题1；英文标题2`
- 若 `listing_errors` 非空，说明哪个列表页在抓取阶段失败。
- 在线检索页面：https://bdy9527.github.io/nature-papers/
```
