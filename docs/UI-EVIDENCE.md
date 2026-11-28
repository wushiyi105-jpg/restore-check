# UI 证据

本仓 v0.1.2 的 11 张真实浏览器截图，均由 Playwright 驱动 Chrome、按 CSS 视口尺寸截取；输入是真实 ZIP 与清单，不是静态样张。

| 文件 | 视口 | 页面 |
| --- | --- | --- |
| `assets/shots/restore-check-landing-1280.png` | 1280×900 | 落地页 |
| `assets/shots/restore-check-workbench-1280.png` | 1280×900 | 恢复台 |
| `assets/shots/restore-check-workbench-768.png` | 768×900 | 恢复台 |
| `assets/shots/restore-check-workbench-390.png` | 390×900 | 恢复台 |
| `assets/shots/restore-check-workbench-360.png` | 360×900 | 恢复台 |
| `assets/shots/restore-check-result-1280.png` | 1280×900 | 恢复报告 |
| `assets/shots/restore-check-result-768.png` | 768×900 | 恢复报告 |
| `assets/shots/restore-check-result-390.png` | 390×900 | 恢复报告 |
| `assets/shots/restore-check-result-360.png` | 360×900 | 恢复报告 |
| `assets/shots/restore-check-blocked-390.png` | 390×900 | 路径穿越被拒 |
| `assets/shots/restore-check-settings-390.png` | 390×900 | 模型设置 |

## 已核对的交互

- 上传 `static/samples/restore-backup.zip` 与 `restore-manifest.csv`，真实跳到恢复报告；6 个文件、5 种结论（一致 4 / 内容变更 1 / 缺失 1 / 额外 1 / 文件 6）。
- 结果页的恢复副本下载来自 `data/artifacts/<id>-restored.zip`，报告 CSV 保留完整 64 位 SHA-256。
- 390 / 360 下逐文件表改为纵向卡片，路径、期望、实际、字节、结论全部可见，不依赖横向滑动。
- 异常场景上传带 `../secret.txt` 的 ZIP，服务端在解压前拒绝，页面显示“ZIP 路径不安全”。

## 未覆盖

- 真实用户试用、真实模型连接、弱网和手机键盘展开仍需实测。
- 本轮没有真实模型 Key；CI 只验证模拟响应与离线样例。
