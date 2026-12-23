# R16-19 公网 IP 走 HTTPS：发布包里的文件与变量

提交 b546908（feature/round16），候选包 `bat-b546908.tar.gz`（1.0.0，sha256 c37b16a6d647998f…，已推到 release-packages，在 bat-2e574e5 之上只加了这一项）。

## 文件

| 文件 | 作用 |
| --- | --- |
| `deploy/Caddyfile.ip` | 直接用，不用复制改名。站点地址和 `default_sni` 取 `{$BAT_PUBLIC_HOST}`；`servers { protocols h1 h2 }`；`tls { issuer acme { profile shortlived } }`；`reverse_proxy 127.0.0.1:{$BAT_PORT:8000} { flush_interval -1 }`；不加 encode，不留邮箱 |
| `deploy/run_caddy.sh` | 由 supervisord 启动。读 `.env`；`BAT_CADDY` 不是 1 时 5 秒后以 0 退出；启用时 `XDG_DATA_HOME=$BAT_DATA_DIR/caddy/data`、`XDG_CONFIG_HOME=$BAT_DATA_DIR/caddy/config`，然后 `exec ${BAT_CADDY_BIN:-/usr/local/bin/caddy} run --config deploy/Caddyfile.ip --adapter caddyfile` |
| `deploy/supervisord.conf` | 新增 `[program:caddy]`，日志 `deploy/run/caddy.out.log`。cron @reboot 拉起 supervisord 时一并启动 |
| `deploy/Caddyfile.example` | 有域名时用的旧示例，保留 |

## 变量（env.example）

| 变量 | 值 |
| --- | --- |
| `BAT_CADDY` | 默认 0；改 1 启用 |
| `BAT_PUBLIC_HOST` | 服务器公网 IP，如 47.93.131.187 |
| `BAT_CADDY_BIN` | 默认 `/usr/local/bin/caddy`（2.10 以上，不随包提供） |
| `BAT_HOST` | 启用时改 127.0.0.1 |
| `BAT_COOKIE_SECURE` | 启用时改 1 |
| `BAT_TRUSTED_PROXIES` | 不用改（127.0.0.1,::1） |

## supervisorctl status 里 caddy 的状态

- `EXITED`：未启用（BAT_CADDY=0），正常。
- `RUNNING`：已启用。
- `FATAL`：启用了但缺 `BAT_PUBLIC_HOST` 或找不到 Caddy，看 `deploy/run/caddy.out.log`。

改了 `.env` 之后：`supervisorctl -c /root/bat/deploy/supervisord.conf restart app caddy`。

## 自检（deploy/cli.sh -m app.cli check）

`BAT_CADDY=1` 时多四行提示，只是提示，不影响“全部通过”：

- Caddy 版本（低于 2.10 警告）；
- HTTPS 证书（还没签到，或剩余不到 3 天时警告）；
- 应用只监听本机（BAT_HOST=127.0.0.1）；
- 登录 Cookie 只走 HTTPS（BAT_COOKIE_SECURE=1）。

## 注意

- 证书在 `/root/bat-data/caddy/data/caddy/certificates/` 下，换发布目录不会丢。清空工具也不会碰。同一 IP 每 7 天最多签 5 张，不要删这个目录。
- 本地验证过：Caddy 2.10.2 的 `adapt` 和 `validate` 通过；supervisord 下三种状态都看过；启用后访问 80 端口会 308 跳到 https。真实签证书只能在服务器上做。
- 签到证书以后，用浏览器打开 `https://<公网 IP>` 登录并提问一次，看等待步骤是否正常推送（flush_interval）。
