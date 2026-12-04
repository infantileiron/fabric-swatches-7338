# 回幕衣间·再生戏服面料替代找样

剧场服装间从回收旧戏服面料里按色差、纤维、手感克重和可裁面积找替代样，同一布卷限制重复曝光。

## 本地运行

运行环境为 Python 3.11.2。只使用标准库，SQLite 以 WAL 模式保存状态。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app deltas --limit 4
python3 -m app --actor demo-viewer --role viewer search examples/query.json
python3 -m app --actor demo-viewer --role viewer search examples/dirty-query.json
python3 -m app --actor demo-viewer --role viewer search examples/order-query.json
python3 -m app operate examples/operation.json --key sample-operation
python3 -m app operate examples/order-operation.json --key sample-order
python3 -m unittest
```

正常样例首条结果为 `FS-17`。异常样例结果为空或需澄清。整套样例首条结果为 `FS-29`。

## 业务流程

- 10:00 按藏青棉布源样找二次复排补片
- 10:05 查看色差与纤维差，不够裁片的样卷不进入候选
- 10:10 用同卷曝光上限压去重复样卡
- 10:20 录入局部污染下调可用长度
- 10:25 整套补片联合配样：同卷样卡共用可裁余量，取总相似度最高的可裁齐方案
- 10:30 确认实领扣减并观察替代排名更新

### 整套订单

一套戏服可一次提交多个裁片（`pieces`），每片按各自的 `source_id` 或原样实测与长宽找料。
同卷样卡共用同一段剩余长度，因此按整单联合规划，选出能全部裁齐且加权总距离最小的方案。
`search` 只读库存、不占料；`confirm-order` 才按整单扣减，并把同卷所有样卡的可用长度一起下调。

确认时会按当前库存重新配样，不信任先前的找样结果：优先保留仍可使用的原配样卡。
若盘点减量或别组已领导致原配样不足，则在不影响其余原配样的前提下尽量留样，并在
`replaced_pieces` 中标出被替换的裁片；若整单无法裁齐，则不扣任何料，`feasible` 为 false 并列出
`unplannable_pieces`。别组领用其他布卷不受影响。两单先后或同时提交都按事务串行扣减，不会超领。
确认请求仍按 `Idempotency-Key` 去重：超时后以同一请求同键重试，读回原领料结果，不会重复扣料。

## HTTP 服务

设置三个不同的 CATALOG_*_TOKEN 后运行 `python3 -m app serve --seed`。使用 Docker 时，也可运行 `docker compose up --build`。默认绑定同机的 8000 端口。

可用接口见 [HTTP 字段](docs/http.md)，上线与回滚规则见 [变更发布](docs/releases.md)。
