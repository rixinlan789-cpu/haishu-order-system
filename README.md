# 海树实业点餐下单系统 · 按时吃饭

手机浏览器报餐，后台统一生成后厨备餐单、分点饮品统计、接待审批表和月度结算表。仓库提供可运行的源码和虚构演示数据。GitHub 地址供下载代码，职工点餐需要另行部署服务。

[项目移交说明](docs/项目移交说明.md) · [管理员手册](管理员手册.md) · [职工使用说明](职工使用说明.md) · [部署与恢复](部署说明.md)

## Windows 快速体验

使用 Python 3.12，在源码根目录打开 PowerShell，首次运行需要联网安装依赖。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_local.py
.\.venv\Scripts\python.exe launch.py
```

浏览器会打开 http://127.0.0.1:8876/ 。选择职工，输入演示姓名「林小满」和 1234。选择管理员时，在本机 private/local.env 查看 ADMIN1 和 PASS1。初始口令随机生成，重复初始化不会重置。下次只需运行最后一行。后台进程号记录在 private/server.pid，停止前请核实进程为本项目的 server.py。

## 接手维护

- 请从[移交说明](docs/项目移交说明.md)开始，先用演示库走完业务，再按需配置独立通讯录库或内测库。
- 真实名单、后台口令、数据库、收款码、私钥、内部照片和原版标识均不在仓库内。公开版采用独立绘制的餐饮插画及文字标识。
- 仅凭姓名和手机尾号即可登录职工端。请限制访问范围，在公网使用前评估冒用风险。
- 代码按 [MIT](LICENSE) 许可发布。公司名称、商标和第三方依赖的权利不随源码许可转让。
