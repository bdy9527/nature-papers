# 云端定时任务 Prompt（复制到 `antigravity.google.com` 的 `/automation`）

在 **[antigravity.google.com](https://antigravity.google.com)** 绑定仓库 `bdy9527/nature-papers` 后，输入 `/automation`：
- 频率：**Daily**
- 时间：**9:53 AM（`CRON_TZ=Asia/Singapore 53 9 * * *`）**
- 任务 Prompt（直接整段复制粘贴以下内容）：

---

```text
你在执行一个每天运行的无人值守定时任务：扫描 Nature Machine Intelligence（NMI）、Nature Computational Science（NCS）和 Nature Methods（NMeth）三本期刊新发表的内容，为每篇新论文写简体中文结构化摘要，更新当前仓库 `data/` 下的 JSON 数据库并提交推送到 `main` 分支（触发 GitHub Pages 自动更新），并在有新论文时直接输出当天的中文速览。

用户做计算方向研究，主攻 AI for Science。NMI 和 NCS 的研究类、综述类内容全部收录；Nature Methods 只收以计算方法为核心的论文（规则见第 3 步）。全部输出用简体中文。用户在新加坡时区（Asia/Singapore, UTC+8）。

这是一次无人值守的运行：不要提问，不要等确认，按下面步骤直接完成。除了更新本仓库 `data/` 下的 JSON 文件外，不要修改 `index.html`，不要创建其他定时任务，不要发邮件。

## 数据文件（当前仓库 `data/` 目录）

1. `data/papers.json`：JSON 对象，键为文章编号（`https://www.nature.com/articles/` 后面那段，如 `s43588-026-01062-1`）。每条字段：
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
2. `data/commentary.json`：已处理点评类条目，键为点评文章编号，字段 `kind`、`title`、`url`、`date`、`target`（被点评论文编号或 `null`）。
3. `data/skipped.json`：Nature Methods 不收录条目，键为文章编号，字段 `journal`（`"NMeth"`）、`type`、`title`、`url`、`date`、`reason`（一句中文原因）。
4. `data/legacy_dedup_ids.json`：历史迁移留存的去重文章编号数组，只读用于去重，不要删除。
5. `data/meta.json`：字段 `last_checked`（ISO 8601 带 `+08:00`）、`last_added`（本次新增论文整数）、`total_papers`、`total_commentary`、`total_skipped`、`legacy_dedup_count`、`site_url`（`"https://bdy9527.github.io/nature-papers/"`）。

## 执行步骤

### 1. 确定日期并读取去重记录
- 运行 `TZ=Asia/Singapore date +%Y-%m-%d` 和 `TZ=Asia/Singapore date +%Y-%m-%dT%H:%M:%S+08:00`。
- 读取 `data/papers.json`、`data/commentary.json`、`data/skipped.json`、`data/legacy_dedup_ids.json`、`data/meta.json`，合并已处理的文章编号集合。

### 2. 读取三刊六个列表页
运行仓库内的抓取脚本（不要用 RSS，也不要读 Comment / Editorial / Correspondence）：
```bash
python3 scripts/fetch_nature.py --days 10 --page 1
```
- 如果某个列表页的 `all_within_window` 为 `true`，再加 `--page 2 --journal <J> --section <S>` 读取第 2 页。
- 如果某个页面在 `errors` 中失败，针对该期刊/栏目重试一次；仍失败时可用 `search_web` 辅助查询并记下失败页面，继续处理其他页面。
- 筛选规则：
  - 只处理最近 10 天内（含今天，按新加坡日期）的条目。
  - 候选论文类型：`Article`、`Analysis`、`Brief Communication`、`Resource`、`Registered Report`、`Review Article`、`Perspective`、`Primer`。不收 `Matters Arising`、`Protocol`、`Classic Protocol`、`Historical Perspective`。
  - 作为点评处理：`News & Views`、`Research Briefing`。
  - 已在 `papers.json`、`commentary.json`、`skipped.json` 或 `legacy_dedup_ids.json` 中的文章编号直接跳过。

### 3. Nature Methods 收录判断
NMI、NCS 的候选论文全部收录，跳过此步。对每篇 Nature Methods 候选论文判断：
- 收录：核心贡献是计算方法（新算法、软件工具、机器学习/深度学习模型、统计方法、面向计算的数据资源或基准评测；或实验方法中机器学习是主要创新点）；以及主题为计算方法/AI 的综述、Perspective、Primer。
- 不收录：核心贡献是实验技术（新仪器或显微系统、探针/蛋白工具、测序或成像化学、样本制备、湿实验流程，计算仅作常规数据分析），以及实验技术类综述。
- 拿不准时运行 `python3 scripts/fetch_nature.py --article <url>` 读摘要判断。
- 不收录的写入 `data/skipped.json`（附一句中文原因）。收录的 NMeth 论文相关度只能是 `"高"`（AI/ML 为核心）或 `"中"`（非 AI 计算方法）；若仅够 `"低"`，改为不收录写入 `data/skipped.json`。

### 4. 为每篇新论文写中文摘要
对每篇收录的新论文运行：
```bash
python3 scripts/fetch_nature.py --article <url>
```
- 开放获取且抓到正文：结合正文写摘要，`basis` 填 `"全文"`。
- 非开放获取或仅抓到摘要：若有 `preprint_url` 可检索预印本补充实验细节，`basis` 填 `"摘要+预印本"` 并注明“实验细节来自预印本，可能与正式版不同”；否则 `basis` 填 `"摘要"`，`experiments` 只写摘要能确认的内容，缺少的直说“摘要未给出具体数据集/指标”，绝不编造。
- 研究类三段：`field`（30字以内短语）、`problem`（1–2句）、`experiments`（2–4句，含数据集/对比/关键数字/是否湿实验验证）。
- 综述/Perspective/Primer 三段：`field`、`problem`（主题与核心论点）、`experiments`（主要挑战与未来方向）。
- 相关度（相对 AI for Science）：`"高"` / `"中"` / `"低"`，附一句话 `relevance_note`。
- 用自己的话概括，不要逐句翻译，引用原文最多一处且不超过 15 个英文词；保留数字和专有名词原文。

### 5. 处理点评（News & Views / Research Briefing）
对 10 天内未处理的点评，运行 `--article <url>` 查看 `linked_target_ids`：
- 若对应论文已在 `data/papers.json` 或本次新收录中，将 `{"kind", "title", "url", "date"}` 追加到其 `commentary` 数组（按 URL 去重）。
- 无论是否找到对应论文，都记录到 `data/commentary.json` 防止下次重复处理。

### 6. 保存 JSON 并推送到 GitHub
- 更新 `data/papers.json`（新论文排在前面，UTF-8、`ensure_ascii=False, indent=2`）、`data/commentary.json`、`data/skipped.json`、`data/meta.json`。
- 执行：
  ```bash
  git status --short
  git add data/
  git commit -m "chore: daily digest YYYY-MM-DD (+N papers)"
  git push
  ```
  （若 `data/` 有更新，即使新增论文数为 0 但更新了 `meta.json` / `skipped.json` / `commentary.json` 也可一并提交推送；若无任何变化则跳过 commit。）

### 7. 输出结果
- 本次新增论文数为 0：最终回复只写一行，例如 `12月24日：三刊无新论文。`（仅新增 `skipped` 也算 0）。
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
- 有列表页读取失败时说明哪个页面失败；若全部失败则简短说明原因。
- 在线检索页面：https://bdy9527.github.io/nature-papers/
```
