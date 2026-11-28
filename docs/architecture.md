# 阅片台设计说明：订购资格、身份核实、观看权三权分立

本系统只用合成编号、合成 PNG 色块和入镜标签在本地演练，**不接真实图像或人脸数据，也不做脸部识别**。
可辨认对象完全以工作室登记的每版入镜记录（已核清 `visible` / 未核清 `unresolved`）为准。

## 1. 三条互相独立的主线

| 主线 | 代码位置 | 关键规则 |
| --- | --- | --- |
| 订购资格 | `album/orders.py` | 付款人能替全组下单、查自己的账务；订单不创建任何认领或同意，不附带阅片资格 |
| 身份核实 | `album/registration.py` | 报名方出具关系存证（`Attestation`），账户以本人身份认领（`Claim`）；学员按既定登记规则办本人阅片 |
| 观看权 | `album/policy.py`、`album/consent.py` | 逐版本核对入镜对象、有效认领、第三人同意与清晰度上限，每次实时重判 |

身份核实与观看权分离的含义：

* 认领只解决“你和这个孩子在这次行程上是什么关系”；
* 同意解决“这一版里其他可辨认的人允不允许你看、能看多清晰”；
* 没有有效认领时，对外只提示无阅片资格，**不透露画面里还有谁、缺谁的同意**。

## 2. 数据模型（`album/model.py`）

* `Person`：入镜对象，`resolved=False` 表示尚未核清身份。
* `Account`：具名账户，类型为 guardian / pupil / payer / staff。
* `Attestation`：报名方关系存证，关系为 guardian（代办）或 self（学员本人）。
* `Claim`：阅片认领，状态 active / stopped；多位监护人各持一条，可分别停止。
* `Consent`：阅览同意，三要素齐全——允许谁（`viewer`）、哪个成片组（`group`）、最高清晰度（`maximum_quality`）。
* `Asset`：一个实际可提供的裁剪/遮挡版本，自带指纹、入镜清单和 `roster_version`/`roster_history`。
* `Decision`：一次判定结果；`basis()`/`basis_hash()` 是缓存凭据绑定的判定依据。
* `ViewingCredential`（`album/cache.py`）：缓存端凭据，绑定依据哈希和入镜清单版本。

清晰度档位 `masked < preview < full`。同意上限和请求档位逐版本比较；
请求高清时**不会**把遮挡版当作替代静默放出（`PolicyEngine.choose_version` 按档位精确匹配）。

## 3. 单次观看判定（`PolicyEngine.evaluate`）

按以下顺序实时计算，不存在一劳永逸的授权：

1. 版本是否已下架、请求清晰度是否覆盖本版；
2. 观看者在该行程是否有有效认领，且认领对象确在本版 `visible` 中——
   订单号、照片相邻位置都不能替代认领（在 `registration.request_claim` 入口直接拦截）；
3. 本版是否存在 `unresolved` 对象，存在即阻断，且不暴露其任何线索；
4. 对本版中每个*其他*可辨认者，查找指向当前观看者、覆盖本成片组、
   清晰度上限不低于本版的有效同意；
5. 输出 `Decision`：主管可见 `denied_reasons` 与逐人 `consent_basis`，
   观看者只拿到 `public_message` 中性文案。

“获准看带遮挡合影不代表高清图也可打开”由第 4 步的清晰度上限和逐版本独立判定保证。

## 4. 入镜补正与缓存失效（`album/cache.py`、`album/service.py`）

* 工作室 `correct_roster` 覆盖该版入镜清单，旧清单保留在 `roster_history`，
  `roster_version` 递增；
* 缓存凭据不存永久授权：`open` 时强制回到登记处按当前登记重判，
  依据哈希变化即视为旧判断失效，凭据被当场撤销并记录 `revoked`；
* 扫描到某观看者对该版本不再合法时：
  * 已发布但从未打开的链接立即吊销，并向所有缓存端下发停止交付指令；
  * 已打开过的凭据保留到下次打开时重判撤销，以留下“旧判断被否定”的完整痕迹；
* 停止指令按端追踪（`pending_stops`），端上确认后 `acknowledge_stop` 销项，
  主管可在 `unfulfilled_stops` 看到哪一端还没落实；
* 补正只影响被纠正的那一个版本，同组其他仍合法的裁剪/遮挡版不整组下架。

## 5. 历史记录与可见性隔离

* 缓存端自己的访问记录（published / fetched / stopped / revoked / stop-acknowledged）
  完整保留，摄影主管（staff）可核查确曾提供过的历史；
* 普通账户只能看到与自己相关的记录；
* 后来才加入相册的成年人（如 A-7）不在主管名单内，看不到任何历史观看者。

## 6. 主管能力（`album/reports.py`）

* `authorization_matrix`：每个版本 × 每个有认领资格账户的当前判定和具体缺项；
* `unresolved_versions`：哪一版仍含未核清入镜对象；
* `roster_changes`：入镜关系补正履历；
* `unfulfilled_stops`：哪个缓存端还有未落实的停止交付；
* `access_history`：历史访问（按身份隔离）；
* 主管还可通过 `AlbumService` 补登素材（`register_asset`）、处理身份纠正和下架版本。

## 7. 本地交付物（`album/tiles.py`）

获准打开时生成：

* 与版本指纹同色稳定的最小 PNG 合成色块（纯标准库 `zlib`/`struct` 写出）；
* `*.labels.json` 侧车，只列该观看者**获准看到**的已核清对象，
  不写未核清对象，也不携带任何像素层面的身份线索。

## 8. 资料到领域的映射

`album/seed.py` 把 `materials/` 下的交换资料装入登记处：

* `accounts/claims/consents/assets/cache_events` 直接映射为对应模型；
* `changes` 由 `AlbumService.apply_change` 按 authority/action 分派
  （studio 的 `correct_roster`、school 的 `stop`）；
* 另补入第二位监护人 A-5、符合本人阅片规则的学员 A-6 与后加入的成年人 A-7，
  用于覆盖多监护人分别停止、学员自服务和历史隔离场景。

## 9. 验证入口

```sh
python3 -m unittest discover -s tests   # 34 个规则测试
python3 demo.py                         # 端到端演练，产物在 local_data/deliveries/
```
