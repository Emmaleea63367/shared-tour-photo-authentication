## 团体相册阅片台的资料
JSON 文件为 UTF-8。每张表有 `id`，该编号在所属集合中唯一。空字符串表示没有值或不适用。零是明确观测值。除另有说明，数字时间以资料所用当地营业日的零点起算，单位为分钟。带发生与接收时间的记录保留两者，单独给出一项的记录无需再推定另一项。时间窗口含起点、不含到期点，日期另有日期规则。

### `accounts.json`
预先核过的具名账户各有来源。
字段为 `id`、`kind`、`subject`、`source`。

### `claims.json`
已核清的代办或查看关系，status 为 active 或 stopped。署名引用由工作室登记。
字段为 `id`、`account`、`depicted`、`trip`、`status`。
所用外部记录引用为 `account` 对应 `accounts.id`。

### `assets.json`
图像版本的独立图块。visible 是工作室当天标注的可辨认对象。每版有单独的字节指纹。
字段为 `id`、`group`、`revision`、`quality`、`visible`、`file_digest`。

### `consents.json`
本人或获准代办人同意的观众和范围。只认可当前仍可使用的正式同意。
字段为 `id`、`depicted`、`viewer`、`group`、`maximum_quality`、`status`。
所用外部记录引用为 `viewer` 对应 `accounts.id`。

### `changes.json`
更正由工作室报入，代办变化由报名处报入。
字段为 `id`、`authority`、`target`、`action`、`at`、`detail`。

### `cache_events.json`
缓存端实际使用记录。published 表示链接已经投到用户端，fetched 表示图块已经打开。
字段为 `id`、`asset`、`viewer`、`at`、`event`、`endpoint`。
所用外部记录引用为 `asset` 对应 `assets.id`、`viewer` 对应 `accounts.id`。

### 图像资料
PNG 色块代表工作室已准备的成片和遮挡版本。素材号对应 images 下的文件。一个图像块可供演练使用，但色块及像素不提供人员身份线索。可识别入镜对象只按独立的工作室记录判断。文件指纹为 SHA-256。
