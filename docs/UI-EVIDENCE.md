# UI 证据

本仓 v0.1.3 的 13 张真实浏览器截图和 1 段 390 宽流程录屏，均由 Playwright 驱动 Microsoft Edge 158、按 CSS 视口截取；输入是真实 ZIP 与清单，不是静态样张。

| 文件 | 视口 | 页面 / 状态 |
| --- | --- | --- |
| `assets/shots/restore-check-v0.1.3-workbench-1280.png` | 1280×900 | 恢复台首屏、空态 |
| `assets/shots/restore-check-v0.1.3-result-1280.png` | 1280×900 | 恢复报告，核验范围与差异优先 |
| `assets/shots/restore-check-v0.1.3-dialog-changed-1280.png` | 1280×900 | 内容变更，完整期望/实际 SHA-256 |
| `assets/shots/restore-check-v0.1.3-settings-1280.png` | 1280×900 | 本机设置 |
| `assets/shots/restore-check-v0.1.3-invalid-manifest-1280.png` | 1280×900 | 非法清单 400，表单上方错误 |
| `assets/shots/restore-check-v0.1.3-workbench-390.png` | 390×844 | 手机恢复台 |
| `assets/shots/restore-check-v0.1.3-busy-slow-390.png` | 390×844 | CDP 限速 900ms，「正在恢复…」 |
| `assets/shots/restore-check-v0.1.3-retry-error-390.png` | 390×844 | 首次 POST 断网，保留 ZIP/清单提示重试 |
| `assets/shots/restore-check-v0.1.3-retry-success-390.png` | 390×844 | 恢复网络后同按钮重试成功 |
| `assets/shots/restore-check-v0.1.3-result-390.png` | 390×844 | 手机报告，差异优先 |
| `assets/shots/restore-check-v0.1.3-dialog-changed-390.png` | 390×844 | 手机单文件完整摘要弹层 |
| `assets/shots/restore-check-v0.1.3-focus-390.png` | 390×520 | 键盘聚焦 ZIP 输入，标签描边 |
| `assets/shots/restore-check-v0.1.3-workbench-360.png` | 360×740 | 360 最窄恢复台 |

录屏：`assets/restore-check-v0.1.3-flow-390.webm`，390×844，包含上传、限速忙态、断网失败、重试成功、结果与异常弹层。

## 已核对的交互

- 桌面记录 `04e146f10317`：真实上传样例 ZIP + 清单，隔离恢复 6 个文件，4 一致 / 1 内容变更 / 1 缺失 / 1 额外。
- 结果页核验范围区块在 1280 为 `1132×186`，差异按钮 3 个；表格「查看」触区 `44×44`；弹层期望和实际 SHA-256 均 64 字符。
- 手机记录 `109b4063151d`：CDP `Network.emulateNetworkConditions` 设 900ms 延迟；首次 POST 切离线失败，错误提示「网络中断，ZIP 和清单仍在表单里；恢复网络后直接点同一按钮重试。」；恢复网络后重试成功，记录页可打开。
- 390×520 键盘焦点：`activeElement=backup`、`visualViewport.height=520`、`scale=1`、上传卡 `outline-style=solid`。
- 报告 CSV 1023 bytes、8 行（表头 + 6 条清单 + 1 额外），MD 1595 bytes；恢复副本 ZIP 815 bytes，下载均 200。
- 非法清单 `not-a-hash` 在第 2 行被拒，页面保留表单并显示「第 2 行 sha256 必须是 64 位小写十六进制」。

## 边界

- 手机、键盘和弱网均为 Playwright/Edge/CDP 模拟，不是真机人工试用或真实运营商网络。
- 真实用户 0、真实模型 Key 0；不宣称 UI 24/30 或 85/100 已签收。

## 真实路由截图（D5）

- 截图不是离线模板渲染：同提交启动 uvicorn，SQLite 中创建真实暂停任务，Playwright 访问 `/app/review-tasks/{task_id}`。
- 宽度：1280 / 768 / 390 / 360；证据 JSON 同时记录取消 POST、恢复 POST 与完成态页面检查。
