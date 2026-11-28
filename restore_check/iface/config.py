"""产品配置：文案、字段、样例和主题只在这里改。"""

PRODUCT = {
  "name": "Restore Check",
  "scope": "local",
  "slug": "restore-check",
  "pkg": "restore_check",
  "cn": "恢复核验",
  "kicker": "试恢复后的逐文件核验",
  "headline": "备份能不能用，跑一次才算。",
  "deck": "清单与恢复目录逐文件比对路径和 SHA-256；缺文件、内容不符和未覆盖项分开列，重复可复现。",
  "action": "核对恢复结果",
  "steps": [
    "导入清单与恢复结果",
    "逐文件校验",
    "导出核验报告"
  ],
  "fields": [
    {
      "name": "manifest",
      "label": "期望清单（path,sha256）",
      "rows": 11
    },
    {
      "name": "actual",
      "label": "实际恢复（path,sha256）",
      "rows": 11
    }
  ],
  "sample": {
    "manifest": "path,sha256\napp/main.py,aaa\nconfig/settings.py,bbb\ndata/db.sqlite,ccc\nstatic/app.css,ddd\ntemplates/base.html,eee\nREADME.md,fff\nLICENSE,ggg\nscripts/run.ps1,hhh\nrequirements.txt,iii\ntests/test_app.py,jjj",
    "actual": "path,sha256\napp/main.py,aaa\nconfig/settings.py,bbb\ndata/db.sqlite,xxx\nstatic/app.css,ddd\ntemplates/base.html,eee\nREADME.md,fff\nLICENSE,ggg\nscripts/run.ps1,hhh\nrequirements.txt,iii\n"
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
