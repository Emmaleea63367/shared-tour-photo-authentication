# 团体相册阅片台
这里保管各业务方交换的本地合成资料，以及基于资料搭建的阅片授权演练系统。
编号、地址和身份均为演练专用。使用 Python 3.11，只用 Python 标准库。

系统不接真实图像或人脸数据，也不做脸部识别：可辨认对象完全按工作室登记的
每版入镜记录判断，图像用 PNG 色块表示。

## 资料工具

字段定义和外部资料约定见 [资料说明](docs/materials.md)，
三权分立与缓存失效设计见 [架构说明](docs/architecture.md)。

```sh
python3 materials.py
python3 materials.py accounts
```

## 阅片授权系统（`album/` 包）

三条主线互相独立：

1. **订购资格**（`album/orders.py`）：付款人下单、查账务，订单不附带阅片资格；
2. **身份核实**（`album/registration.py`）：报名方核实关系后，账户以本人身份认领，
   学员可按既定登记规则办本人阅片，多位监护人的代办权可分别停止；
3. **观看权**（`album/policy.py`、`album/consent.py`）：逐版本核对入镜对象、
   第三人阅览同意和清晰度上限；未核清对象或缺同意时只给不暴露旁人身份的状态。

缓存端凭据（`album/cache.py`）绑定判定依据，入镜关系补正后旧凭据重判失效；
失去观看权的版本停止交付，历史访问保留给摄影主管核查，不对后来加入的成年人展示。

```sh
# 资料格式与全部业务规则测试
python3 -m compileall -q materials.py album tests
python3 -m unittest discover -s tests

# 端到端演练：认领、同意、选版、补正失效、停止交付、主管核查、本地落图
python3 demo.py
```

演练产物（合成 PNG 与入镜标签侧车）写入 `local_data/deliveries/`，该目录不入库。
