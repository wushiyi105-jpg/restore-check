# Restore Check v0.1.4

## 新增

- AI 恢复复核：规划 → 判断 → 解释 → 恢复处置备忘录。
- 四个只读工具：`restore_context`、`differences`、`file_context`、`recovery_basis`；最多 5 步，工具结果改变下一步。
- 有缺失/内容变更时风险至少 high；只有额外文件时至少 medium；干净记录直接结束。
- 备忘录可编辑、可保存、可导出 Markdown；保存走 revision 校验，旧页面返回 409 并保留输入。
- 结果页新增“AI 复核本次恢复”入口；复核页支持桌面双栏和手机单列。

## 验证

- 本地：27/27，JUnit 0 failures / 0 errors / 0 skipped；ruff / mypy / lock / sync 通过。
- 代码提交 `565502a` CI：run `46759890253` / job `143045394095` success；artifact `15546034731`。
- tag 目标 `2f767e0` CI：run `46760686114` / job `143048139455` success；artifact `15547411754`，5,769 bytes。
- UI：6 张同提交截图，1280/390 无横向溢出；工具轨迹 5 步；409 保留输入后恢复保存成功。
- 分支：有差异走完整工具链，干净记录只走 `restore_context → finish`。

## 边界

本地 OpenAI 兼容测试桩不是真实模型；真实模型质量、费用和真实用户试用尚未验证。恢复核验只比较清单内路径与隔离目录实际字节，不验证备份来源、加密、权限、数据库一致性或业务可用性。CI 不调用第三方模型，也没有 Docker/GHCR。
