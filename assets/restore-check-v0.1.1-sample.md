# 恢复核验报告

8 个文件一致，2 个问题，0 个额外文件。

- **文件**：10
- **一致**：8
- **问题**：2

## 逐文件核验
| 路径 | 期望 | 实测 | 结论 |
| --- | --- | --- | --- |
| app/main.py | aaa | aaa | 一致 |
| config/settings.py | bbb | bbb | 一致 |
| data/db.sqlite | ccc | xxx | 内容不符 |
| static/app.css | ddd | ddd | 一致 |
| templates/base.html | eee | eee | 一致 |
| README.md | fff | fff | 一致 |
| LICENSE | ggg | ggg | 一致 |
| scripts/run.ps1 | hhh | hhh | 一致 |
| requirements.txt | iii | iii | 一致 |
| tests/test_app.py | jjj | — | 缺失 |

## 差异
- data/db.sqlite：SHA-256 不一致
- tests/test_app.py：恢复目录没有这个文件
