# Restore Check v0.1.3 发布证据

日期：2026-11-30。仓库：`wushiyi105-jpg/restore-check`。Release：`462498932`，tag `v0.1.3`。

## 版本对象

- annotated tag object：`a1370ef3aba90e81f8090c6a274bf4d8b7ceac11`
- tag target：`90f4d87194a35e18aaaab73a944801b163607986`
- 代码提交：`3237a81eac4d78ae94c45c6b1dd3ff6a8fb6529b`
- 证据/文档提交：`90f4d87`
- `v0.1.2` tag/Release 未移动；`v0.1.3` 是新增版本

## 同提交门禁

| 项 | 结果 |
| --- | --- |
| tag CI | run `46285088803`，job `141415786514`，success |
| 测试 | 23/23 passed，0 failed / 0 errors / 0 skipped |
| coverage | 837 valid / 651 covered / 77.78% |
| 静态检查 | `ruff check .` 全过；`mypy restore_check` 20 source files 0 issue |
| 旧库 | v0.1.2 样本库 24576 bytes 升级到 `0001`，`legacyv01201` 保留，摘要「4 个一致，1 个内容变更，1 个缺失，1 个额外文件。」 |
| master 代码 CI | run `46284776194`，job `141414809319`，success |
| master 文档 CI | run `46284971021`，job `141415418286`，success |

tag CI artifact `pytest-report` ID `15319342689`，4540 bytes，SHA-256 `da75fd50f9c2db323b09127f9c2a80bde0eef90c360c87d9337a85c0723d0b91`。

## Release 附件（13 个）

| 资产 | bytes | SHA-256 | GitHub asset id |
| --- | ---: | --- | --- |
| `restore-check-v0.1.3-shots-13.zip` | 1159505 | `0fa2b325682497baf4c622f4a69d2d1f75d3d40fc1e6aea8dfb190384f30bdf3` | 809087004 |
| `restore-check-v0.1.3-ui.json` | 6961 | `08b19c6955c28d3b1be8d0dbf09f52b293f4d32c536e5ce5a3b7a75c70b26b55` | 809087109 |
| `restore-check-v0.1.3-report.csv` | 1023 | `00eb0a05937067dd08136eda4b9e99d9680d99751469193934d11a55fcbb621d` | 809087158 |
| `restore-check-v0.1.3-report.md` | 1595 | `0417b4b7d65b28737f644d34028fad32a180a96287cb1f611d4e4a554bb70b29` | 809087213 |
| `restore-check-v0.1.3-restored.zip` | 815 | `72ec9bd6f2adf7f84f7c7141af5a2ecdf1260a113d6f37180d2b26d488bacb2d` | 809087274 |
| `restore-check-v0.1.3-flow-390.webm` | 436354 | `8738d41592ad070b0d0ccf2e7c6d41e889b6465c7cfaa26d0e3e69889a49ba7a` | 809087325 |
| `restore-check-v0.1.3-junit.xml` | 2779 | `7e4db20084f9fbfe4f6d0158ae648bec124281594eed9ccacdfb7186db16cde3` | 809087379 |
| `restore-check-v0.1.3-coverage.xml` | 33738 | `fe9eb7bef8f53d2c1c773bd3e527ada95e8a43b563a08de7d2dddcfe466d34ce` | 809087407 |
| `restore-check-v0.1.3-tag-ci.log` | 35204 | `29e2819ed8b8c5bc43102784b2921f01860ba047d12b4dfb78e1930517b55625` | 809087437 |
| `restore-check-v0.1.3-tag-ci-artifact.zip` | 4540 | `da75fd50f9c2db323b09127f9c2a80bde0eef90c360c87d9337a85c0723d0b91` | 809087467 |
| `restore-check-v0.1.3-legacy-v012-upgraded.db` | 24576 | `3de6f4304bc86d29823c49c0d20e75298116b2699749b2cf95b83d3e49a158f0` | 809087497 |
| `restore-check-v0.1.3-legacy-check.txt` | 310 | `0df2fa2350534ced0bc345e9b8e134f10d06c2e9150e5d6eba656418ac3ee5f7` | 809087536 |
| `SHA256SUMS.txt` | 1220 | `63cdc0bc1a28831a076f19f544733cbe46b5bea76694e53e5ab8596e8bca9531` | 809087594 |
## 下载复验

- 13 个附件全部从 Release 下载，逐一复算 SHA-256；13/13 与 staging 和 GitHub API `digest` 一致。
- 截图 ZIP 打开后 13 个条目，名称覆盖 1280/390/360。
- JUnit 23 tests / 0 failures / 0 errors / 0 skipped；coverage XML line-rate `0.7778`，837 valid / 651 covered。
- 旧库检查文本与升级 DB 均从 Release 下载；DB `24576` bytes，`alembic_version=0001`，1 条 `legacyv01201`。
- `SHA256SUMS.txt` 1220 bytes；其中 12 个业务/证据文件的摘要与逐一复算一致。

## 边界

- 真实用户 0、真实模型 Key 0；手机/键盘/弱网为 Playwright + Edge + CDP 模拟，不是真机人工试用或真实运营商网络。
- 本机无 Docker；本仓本轮不新增 Docker 声明。
- 不宣称 UI 24/30 或 85/100 已签收。

