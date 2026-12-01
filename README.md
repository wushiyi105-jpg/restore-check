# Restore Check

**恢复核验。上传备份 ZIP 与期望清单，在隔离目录真实解压，按落盘文件字节计算 SHA-256；一致、缺失、内容变更和额外文件分开列。**

Restore Check 只回答一个时刻：这份备份能不能恢复。输入是用户手里的真实备份包和清单，输出是一份能带走、能复核的逐文件报告与恢复副本。

发布：[v0.1.4 Release](https://github.com/wushiyi105-jpg/restore-check/releases/tag/v0.1.4) · 同提交 tag CI 27/27。

## 真实样例

工作台可下载样例 `restore-backup.zip` 与 `restore-manifest.csv`，上传后得到：

- 6 个文件
- 4 个一致
- 1 个内容变更（`config/settings.json`）
- 1 个缺失（`LICENSE`）
- 1 个额外文件（`notes/private.txt`）

样例不是静态效果图：页面、报告 CSV 和下载的恢复副本都来自同一次真实解压与哈希计算。

## 跑起来

```powershell
uv sync --locked
uv run python -m restore_check web --port 8000
```

打开 `http://127.0.0.1:8000`。数据库默认 `data/restore-check.db`，可用 `RESTORE_CHECK_DB` 覆盖。

## 主流程

1. 上传备份 ZIP 与期望清单 CSV
2. 先校验清单和 ZIP 路径、类型、Windows 目标冲突及 200 文件/50 MB 配额，通过后才在 `data/restores/<record-id>/root` 隔离目录解压
3. 对每个实际文件流式计算 SHA-256
4. 与清单比对：一致 / 缺失 / 内容变更；清单外文件列为额外
5. 下载恢复副本 ZIP、报告 CSV 或 Markdown

清单必须包含 `path,sha256` 两列，SHA-256 为 64 位小写十六进制。ZIP 上限 50 MB 解压总量、200 个文件；含 `..`、绝对路径、符号链接、重复路径、Windows 保留名或大小写/文件目录冲突的包会被拒绝，不会写进隔离目录。清单或 ZIP 失败会清理本次上传、恢复目录和恢复副本，之前成功的报告保留。

## 页面

| 页面 | 路径 | 用途 |
| --- | --- | --- |
| 落地页 | `/` | 用途、真实结果、开始入口 |
| 工作台 | `/app` | 上传 ZIP 与清单、下载样例、最近处理 |
| 记录列表 | `/app/records` | 历史报告 |
| 结果详情 | `/app/records/{id}` | 指标、逐文件核验、下载恢复副本 |
| AI 复核入口 | `/app/records/{id}/review` | 确认发送范围，启动判断/解释/备忘录 |
| AI 复核记录 | `/app/reviews/{id}` | 判断、解释、工具轨迹、可编辑备忘录 |
| 复核 Markdown | `/app/reviews/{id}.md` | 导出已保存的恢复处置备忘录 |
| 恢复副本 | `/app/records/{id}/download.zip` | 隔离目录中的实际文件重打包 |
| CSV / Markdown | `/app/records/{id}.csv`、`.md` | 完整 SHA-256 的可复核导出 |
| AI 助手 | `/app/assistant` | 文本 → 候选字段，用户确认 |
| 个人主页 / 设置 | `/app/me`、`/app/settings` | 本机身份与模型配置 |
| 帮助 | `/help` | 数据位置、失败恢复 |

## AI 边界

本仓的核心输入是 ZIP 和清单文件，AI 不能代替用户生成真实备份。v0.1.4 的 AI 复核分为四段：

1. **规划**：先读 `restore_context`；有差异时读取 `differences`，再读取一条阻断路径的 `file_context`，最后读取 `recovery_basis`；最多 5 步，工具结果会改变下一步。模型不能请求任意文件路径、目录、SQL 或网络地址。
2. **判断**：输出风险等级、差异类型、判断理由、可定位引用和待核实；有缺失/内容变更时风险至少为 high，额外文件至少为 medium。
3. **解释**：说明一致、内容变更、缺失、额外各多少，点名阻断路径，并说明为什么不能直接覆盖生产。
4. **生成**：生成可编辑、可保存、可导出的恢复处置备忘录；保存走 revision 校验，旧页面提交返回 409 并保留本次编辑。

模型只读应用层整理的记录 ID、备份文件名、摘要、指标、差异路径、期望/实际 SHA-256、字节和工具返回；不发送恢复目录绝对路径、上传原文件、文件内容、Key 或设置。文件数、哈希和一致/变更/缺失/额外由领域层计算，模型不改写。未配置、鉴权失败、限流、超时或 JSON 不合法时保留原记录，不用本地规则假装 AI。模型设置页 `/app/settings/ai` 支持保存、替换、删除 Key 和主动测试连接；Key 以 Fernet 密文本机保存，页面只显示末四位。真实模型连接待用户用自己的 Key 验证，CI 不调用第三方模型。

## 工程

FastAPI + Jinja + SQLite + SQLAlchemy + Alembic + Pydantic + Typer，Python ≥3.10。分层为 `domain/`、`app/`、`ports/`、`adapters/`、`iface/`；Web 与 CLI 共用 `app/service`。

```powershell
uv run ruff check .
uv run mypy restore_check
uv run pytest --cov=restore_check
uv run alembic upgrade head
```

## 已知边界

- 本地单机版，无多用户登录；身份与偏好存 `data/settings.json`。
- 恢复只覆盖 ZIP 形态的备份；不处理加密 ZIP、分卷 ZIP 或数据库原生备份。
- 解压与哈希在本机完成，大包会受 50 MB / 200 文件上限约束。
- 真实用户试用与收费假设尚未验证；本轮没有真实模型 Key，CI 使用模拟响应。

## 许可

MIT。

## 界面证据

以下为本机实跑、Playwright + Edge 无头截图的真实页面，不是效果图；同一提交 `v0.1.3` 共 13 张截图和 1 段 390 宽流程录屏：

![工作台 1280](assets/shots/restore-check-v0.1.3-workbench-1280.png)

![结果 1280](assets/shots/restore-check-v0.1.3-result-1280.png)

![结果 390](assets/shots/restore-check-v0.1.3-result-390.png)

![慢网重试 390](assets/shots/restore-check-v0.1.3-retry-error-390.png)

- 桌面工作台 1280、手机 390 / 360 均已跑真实上传、隔离解压和报告下载。
- 结果页先列核验范围与差异，点击单条异常可看完整期望/实际 SHA-256；390 宽也一样。
- 慢网/断网：CDP 限速 900ms，首次 POST 断网失败，表单保留文件，恢复网络后同一按钮重试成功；录屏见 `assets/restore-check-v0.1.3-flow-390.webm`。

### v0.1.4 AI 复核证据

同一提交 `v0.1.4` 的 6 张真实页面截图（本地 OpenAI 兼容测试桩，不是真实模型）：

![复核前确认 1280](assets/shots/restore-check-v0.1.4-review-consent-1280.png)

![AI 复核 1280](assets/shots/restore-check-v0.1.4-review-1280.png)

![保存备忘录 1280](assets/shots/restore-check-v0.1.4-review-saved-1280.png)

![旧页面 409 1280](assets/shots/restore-check-v0.1.4-review-conflict-409-1280.png)

![冲突恢复后保存 1280](assets/shots/restore-check-v0.1.4-review-recovered-1280.png)

![AI 复核 390](assets/shots/restore-check-v0.1.4-review-390.png)

- 工具轨迹为 `restore_context → differences → file_context → recovery_basis → finish`，5 步；干净记录只走 `restore_context → finish`。
- 旧页面保存返回 409，本次输入保留；回填当前 revision 后可直接再次保存。
- 1280 与 390 均无横向溢出；完整检查见 `assets/evidence/restore-check-v0.1.4-review-ui.json`。

## 作者

Beatriz Heinbach · 邮箱 BeatrizHeinbach@outlook.com
