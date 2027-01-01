# Optional proxies and ProxyMania

You can download public media with a direct connection. For optional features, check the [requirements](setup.md#requirements) and [security guidance](../SECURITY.md#proxy-credentials) first. [Back to XDrop](../README.md)

[Local proxies](#local-proxies) · [Import and export](#import-and-export) · [Transport and storage](#transport-and-storage) · [ProxyMania](#proxymania) · [Balance and prices](#balance-and-prices) · [Display currency](#display-currency) · [Orders and payments](#orders-and-payments) · [Русский](#русский) · [简体中文](#简体中文)

## Local proxies

Click the globe button **Proxies** in the top bar. The default **Direct** mode uses no proxy. Import leaves the connection mode unchanged. Choose **Fixed proxy** or **Rotate once per post**, optionally select a country for rotation, and click **Apply**. The list filter only changes the rows you see. Apply connection changes before looking up another post.

A shared budget admits one request start per second across lookups, previews, downloads, retries and checks. Each post keeps its original route. XDrop respects Retry-After across the pool and does not change the route to retry an access denial or a throttle. Connection errors put an address on a 60-second cooldown. Failed rows remain in the report for manual retry. If no eligible route remains, the queue pauses before the next post. Repair the pool and resume, or explicitly select Direct.

The footer shows the configured connection mode and rotation country. Click it to open the manager. Both the local and ProxyMania lists start at six rows per page. Select 10, 25, 50 or 100 for larger screens. Click a page number or type a number and press Enter. First and last pages stay accessible on long lists. The header checkbox selects the visible page. Selections persist across pages within a filter. Changing filters clears the selection.

## Import and export

Use a UTF-8 TXT or CSV up to 1 MiB. The local pool holds up to 5,000 entries. The default TXT layout is `ip:port:login:pass`. A password may contain colons. `ip:port@login:pass`, `login:pass@ip:port`, `ip:port` and a custom layout are available. For example, `{ip}|{port}|{login}|{pass}` uses literal separators. Put IPv6 literals in square brackets in TXT. Use a public gateway hostname or public IP. No automatic location lookups occur.

Full CSV uses this header and preserves country, protocol, network and VLESS profiles. Example hosts below are illustrative.

```csv
address,port,login,password,protocol,country,network,profile
ams.example.org,1080,,,socks5,NL,shared,
hanoi.example.org,8443,,,https,VN,5G,
```

`protocol` accepts `socks5`, `http`, `https` and `vless`. `country` is an optional two-letter country code. `network` accepts an empty value, `shared`, `datacenter`, `4G` or `5G`. Network type and country are labels. A gateway address family does not guarantee an exit address family. CSV can also omit optional columns, using the import form for defaults.

**Check format** shows masked results, duplicate lines and errors without contacting gateways. **Only add new entries** preserves matching records. **Update matches** updates records with the same protocol, gateway, port and username. VLESS matching includes the profile without its display label. **Replace country group** requires a country and confirmation. Re-select a fixed route after replacing the group. Export uses all entries unless you select rows. Use CSV for mixed profiles or ambiguous delimiters. CSV quotes fields and prefixes spreadsheet formula markers with an apostrophe. Import reverses that escaping for XDrop exports.

## Transport and storage

Install curl 7.68+ with HTTPS proxy support. SOCKS5 resolves destination names remotely. HTTP CONNECT is a plain connection to the gateway. HTTPS verifies the gateway TLS certificate too. Only use a trusted network for plain HTTP or SOCKS5 credentials. Destination HTTPS certificates are always checked. A provider advertising HTTPS *destinations* may require HTTP CONNECT.

VLESS support is experimental. Install a recent Xray-core with flat outbound settings as `xray` on PATH. Use a `vless://` URI with a UUID, `security=tls`, `encryption=none` and `type=tcp` or `type=ws`. Optional fields include `sni`, `host` and `path` for WebSocket, and `flow=xtls-rprx-vision` for TCP. Other transports, insecure TLS and arbitrary client configurations are rejected. XDrop starts an isolated process per request with an authenticated localhost SOCKS port. It passes the configuration on standard input and closes the process with the stream. It never sets a system proxy.

Session storage is the default. To persist the pool, install `libsecret-tools`, unlock your desktop keyring, enable the keyring option and click **Apply**. The connection mode persists even without saved credentials. A missing pool blocks proxy mode after restart. Each update uses a separate keyring entry. Remove obsolete entries in your desktop keyring if cleanup fails. Password reveal lasts ten seconds. Copy includes credentials. Clipboard managers and exported files can retain them.

The pulse button sends one HTTPS HEAD request to `api.fxtwitter.com` through the selected proxy. A verified response demonstrates connectivity even if the requested page is unavailable. Rate limits pause requests and are excluded from the sample. Latency includes setup. The counters show successful checks out of completed checks over 24 hours and seven days. They do not measure continuous uptime. Optional sampling checks one entry every 15 minutes while the tab runs. It is off by default.

## ProxyMania

Open **Proxies → ProxyMania** and enter your [API v2](https://proxymania.world/en/devapi) key locally. The Python service connects directly over HTTPS to `proxymania.dev` only when requested. It bypasses download routes and system proxy variables. The service sees your direct connection IP. XDrop clears the input on submission and keeps the key in process memory until **Disconnect** or application exit. Closing the dialog leaves the session available to tabs of the same running XDrop instance.

To reconnect across launches, install `libsecret-tools` and unlock your desktop keyring. Select **Remember the API key in the system keyring** before connecting. This is off by default. Only a successful connection can save a key. XDrop stores a separate **XDrop ProxyMania** entry and writes a random reference in the profile. A failed save shows a warning and leaves the session usable.

On the first visit to **ProxyMania** after a restart, XDrop looks up the saved key and loads the account. No account requests run at startup. **Disconnect** ends the session and keeps the saved key. Choose **Use saved key** to reconnect. **Forget key** asks for confirmation, deletes the keyring entry and disconnects. Imported proxies and the order journal remain. If the keyring is locked, unlock it and retry. Removing just the local reference can leave a keyring entry behind. Check your password manager before using that fallback.

### Balance and prices

The [ProxyMania balance API](https://proxymania.su/en/devapi/get_balance) reports the account balance in RUB. A direct card purchase on the website can leave this balance at zero. **Check balance** requests only the latest balance and keeps your page and selections. XDrop shows the last successful read time. A dash means the balance is unavailable.

### Display currency

Choose **Settings → ProxyMania currency** or change **Currency** below the balance. Both controls save the same preference. **Auto** follows the interface language (Russian → RUB, English → USD, Simplified Chinese → CNY). Choose RUB, USD or CNY to keep that currency when switching languages. Existing profiles start in Auto.

For USD and CNY, **Manual rate** takes rubles per unit. To request [Bank of Russia reference rates](https://www.cbr.ru/development/SXML/), choose **Bank of Russia** and press **Get rate** or **Update rate**. Only those buttons contact `www.cbr.ru`. The response includes both currencies. An active manual rate for the other currency stays selected.

XDrop keeps each source and its original date in `display-rates.json`. Switch between saved sources offline for up to seven days. Clearing a currency removes both of its rates. Nonzero amounts stay in RUB until a rate is available. Zero needs no rate. A manual rate that matches one website quote may differ from a later one.

### Orders and payments

**Check a price before funding the account.** Use **Buy proxies** to request a [price](https://proxymania.su/en/devapi/get_price). If the balance falls short, XDrop shows a read-only estimate without payment controls. A new calculation is required after funding. Estimates may differ from website and card rates. Confirmation, funds checks and accounting always use the provider's original RUB amounts. XDrop never collects card details.

- A single account operation accepts up to 1,000 selected proxies. When a rate limit applies, wait for the countdown and retry manually.
- Refresh balance, availability and inventory manually. Filter by country or expiration within seven days. Dates use UTC+3. Check up to ten proxies of one type at once. These checks originate at ProxyMania. Use the local pulse button to verify the route from your computer.
- Select active entries, choose SOCKS5 or HTTP CONNECT and confirm adding them to XDrop. Repeat to update linked endpoints. Nothing is pruned automatically. Manually entered duplicates block the import. The existing connection mode and keyring preference stay in effect. Disconnecting leaves imported proxies in the local pool.
- Review affected IDs before changing comments or IP authorization. An empty comment clears the previous one. IP authorization can allow access without a password for the entire order. After changes, refresh the list and import updated entries again.
- The catalog supports IPv4 Shared, IPv4, IPv6, ISP and mobile plans when offered. Select a country, term, protocol and quantity. Select an operator and city if offered. Review the RUB total and remaining balance before confirming. The preview expires after 90 seconds. XDrop checks price and balance again on submission. **Renewal uses the new purchase price as an estimate. The actual charge can differ.** Only proceed if you accept the provider's final rate.
- Each paid action requires a checkbox and a separate confirmation. XDrop never schedules charges or resubmits a payment. Refresh balance and inventory after an order. If a response is lost, reconnect with the same key and profile, then check the last order by request ID. Keep the profile intact until the result is clear. For a partial result or a missing order, check the provider's transaction history before manually unlocking payments. Contact the provider if in doubt.

See [local data](setup.md#local-data) for the order journal and saved settings. If a batch pauses because a route is unavailable, [check the queue](downloads.md#pause-and-resume) before resuming.

## Русский

Для прокси нажми на глобус, импортируй TXT или CSV, выбери режим и нажми «Применить». По умолчанию подключение прямое. В меню «Прокси» можно открыть ProxyMania и вручную добавить выбранные адреса. Вводи ключ API только в локальном окне. Чтобы не вводить его после каждого запуска, отметь «Запомнить API-ключ в системной связке ключей» перед подключением.

«Сверить баланс» обновляет только сумму на счёте ProxyMania. При оплате картой на сайте она может остаться нулевой. Цену можно посмотреть и без пополнения счёта. Выбери «Настройки» → «Валюта ProxyMania» → USD, чтобы видеть оценки в долларах с русским интерфейсом. Под балансом выбери «Свой курс» и введи количество рублей за доллар или запроси курс Банка России. Списание со счёта всегда в рублях.

## 简体中文

使用顶部的地球图标导入 TXT 或 CSV 代理列表。选择连接模式并点击应用。默认直接连接。可在代理窗口打开 ProxyMania，手动添加选中的代理。仅在本地窗口中输入 API 密钥。连接前可勾选“将 API 密钥保存到系统密钥环”，以便下次自动连接。

点击“核对余额”可单独刷新账户余额。余额不足时仍可查看报价。可在设置或账户余额下方选择显示货币。自动模式下，简体中文界面默认显示人民币。选择“手动汇率”并输入每元人民币对应的卢布数，或主动获取俄罗斯央行汇率。换算金额仅供参考，实际扣款以卢布为准。

---

[XDrop](../README.md) · [Setup](setup.md) · [Downloads](downloads.md) · [Gallery](gallery.md)
