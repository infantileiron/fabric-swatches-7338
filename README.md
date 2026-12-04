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
python3 -m app operate examples/operation.json --key sample-operation
python3 -m unittest
```

正常样例首条结果为 `FS-17`。异常样例结果为空或需澄清。

## 业务流程

- 10:00 按藏青棉布源样找二次复排补片
- 10:05 查看色差与纤维差，不够裁片的样卷不进入候选
- 10:10 用同卷曝光上限压去重复样卡
- 10:20 录入局部污染下调可用长度
- 10:30 确认实领扣减并观察替代排名更新

## HTTP 服务

设置三个不同的 CATALOG_*_TOKEN 后运行 `python3 -m app serve --seed`。使用 Docker 时，也可运行 `docker compose up --build`。默认绑定同机的 8000 端口。

可用接口见 [HTTP 字段](docs/http.md)，上线与回滚规则见 [变更发布](docs/releases.md)。
