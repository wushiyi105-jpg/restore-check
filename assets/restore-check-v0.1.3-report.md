# 恢复核验报告

隔离目录恢复 6 个文件，按实际字节计算 SHA-256：4 个一致，1 个内容变更，1 个缺失，1 个额外文件。

- **文件**：6
- **一致**：4
- **内容变更**：1
- **缺失**：1
- **额外**：1

## 逐文件核验
| 路径 | 期望 SHA-256 | 实际 SHA-256 | 字节 | 结论 |
| --- | --- | --- | --- | --- |
| app/main.py | 6ebdefc62a5199c0a90fc7ec0bbef175eb1a0bf4239240d6b5793149aee2fdf8 | 6ebdefc62a5199c0a90fc7ec0bbef175eb1a0bf4239240d6b5793149aee2fdf8 | 20 | 一致 |
| config/settings.json | b21c97c88f080abf93d9b70c73983be3b7a16797ef93503020f49a44e07411ef | bb73b02825aee8b54a92609a5d6dd5337947fb6ea20b3774c93142b01e24c11a | 30 | 内容变更 |
| data/customers.csv | f64190bc0175bfbcc3da34821dd051892cf1ecb8d712d572f94242440f6ff9a2 | f64190bc0175bfbcc3da34821dd051892cf1ecb8d712d572f94242440f6ff9a2 | 20 | 一致 |
| README.md | 8960af81f68218b42db9ece997a87d6474ec2323a3f8a20c47c12775b2edc99f | 8960af81f68218b42db9ece997a87d6474ec2323a3f8a20c47c12775b2edc99f | 40 | 一致 |
| static/logo.txt | 00c59ff59624ac8e1bffb5070321051e6911061c5847687e80d8f3d65ca6f6e6 | 00c59ff59624ac8e1bffb5070321051e6911061c5847687e80d8f3d65ca6f6e6 | 8 | 一致 |
| LICENSE | 267f7a2e19dfa9df99af774520985a0e521925293ea5b7e767ab06969d06bf91 | — | — | 缺失 |
| notes/private.txt | — | a1e0fe67e51bbfedff51a64a5cd3f8c46d0cb874a17914ace538b8985974be23 | 27 | 额外 |

## 差异
- config/settings.json：SHA-256 不一致，文件内容已变更
- LICENSE：恢复目录没有这个文件
- notes/private.txt：不在期望清单中的额外文件
