"""产品配置：文案、字段、样例和主题只在这里改。"""

from typing import Any

PRODUCT: dict[str, Any] = {
  "name": "Restore Check",
  "scope": "local",
  "slug": "restore-check",
  "pkg": "restore_check",
  "cn": "恢复核验",
  "kicker": "试恢复后的逐文件核验",
  "headline": "备份能不能用，跑一次才算。",
  "deck": "上传 ZIP 和期望清单，在隔离目录真实解压，按实际文件计算 SHA-256；一致、缺失、内容变更和额外文件分开列。",
  "action": "在隔离目录试恢复",
  "steps": [
    "上传 ZIP 与期望清单",
    "隔离目录真实解压并计算 SHA-256",
    "逐文件核对并下载报告"
  ],
  "fields": [
    {
      "name": "backup",
      "label": "备份 ZIP",
      "type": "file",
      "accept": "application/zip,.zip",
      "hint": "≤50 MB 解压后总量，≤200 个文件；拒绝路径穿越和符号链接"
    },
    {
      "name": "manifest",
      "label": "期望清单 CSV（path,sha256）",
      "type": "file",
      "accept": "text/csv,.csv",
      "hint": "sha256 必须是 64 位小写十六进制；路径使用 / 分隔"
    }
  ],
  "sample": {
    "manifest": "path,sha256\napp/main.py,6ebdefc62a5199c0a90fc7ec0bbef175eb1a0bf4239240d6b5793149aee2fdf8\nconfig/settings.json,b21c97c88f080abf93d9b70c73983be3b7a16797ef93503020f49a44e07411ef\ndata/customers.csv,f64190bc0175bfbcc3da34821dd051892cf1ecb8d712d572f94242440f6ff9a2\nREADME.md,8960af81f68218b42db9ece997a87d6474ec2323a3f8a20c47c12775b2edc99f\nstatic/logo.txt,00c59ff59624ac8e1bffb5070321051e6911061c5847687e80d8f3d65ca6f6e6\nLICENSE,267f7a2e19dfa9df99af774520985a0e521925293ea5b7e767ab06969d06bf91",
    "actual": "path,sha256,size\napp/main.py,6ebdefc62a5199c0a90fc7ec0bbef175eb1a0bf4239240d6b5793149aee2fdf8,20\nconfig/settings.json,bb73b02825aee8b54a92609a5d6dd5337947fb6ea20b3774c93142b01e24c11a,30\ndata/customers.csv,f64190bc0175bfbcc3da34821dd051892cf1ecb8d712d572f94242440f6ff9a2,20\nREADME.md,8960af81f68218b42db9ece997a87d6474ec2323a3f8a20c47c12775b2edc99f,40\nstatic/logo.txt,00c59ff59624ac8e1bffb5070321051e6911061c5847687e80d8f3d65ca6f6e6,8\nnotes/private.txt,a1e0fe67e51bbfedff51a64a5cd3f8c46d0cb874a17914ace538b8985974be23,27"
  },
  "theme": {
    "bg": "#ecebe8",
    "surface": "#faf9f5",
    "ink": "#292823",
    "muted": "#6d6b62",
    "line": "#d5d2c8",
    "accent": "#33645c",
    "accent2": "#a36032",
    "radius": "4px",
    "font": "system-ui, sans-serif",
    "serif": "Georgia, serif"
  },
  "layout": "split"
}
