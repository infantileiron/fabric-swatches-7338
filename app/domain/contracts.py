PROFILE = {
    "title": "回幕衣间·再生戏服面料替代找样",
    "summary": "剧场服装间从回收旧戏服面料里按色差、纤维、手感克重和可裁面积找替代样，同一布卷限制重复曝光。",
    "direction": "多维相似检索、替代推荐与多样性重排",
    "object": "实体样卡、布卷、色度和纤维实测、可用长度",
    "outcome": "提供可裁替代样、逐维距离、同卷去重和领料复核",
    "workflow": [
        "10:00 按藏青棉布源样找二次复排补片",
        "10:05 查看色差与纤维差，不够裁片的样卷不进入候选",
        "10:10 用同卷曝光上限压去重复样卡",
        "10:20 录入局部污染下调可用长度",
        "10:25 整套补片联合配样：同卷共用余量，取总相似度最高且裁得齐的方案",
        "10:30 确认实领扣减并观察替代排名更新",
    ],
}
RECORDS = [
    {"id": "FS-11", "roll": "ROLL-A", "title": "藏青棉斜纹源样", "lab": [29, 2, -19],
     "fiber": {"cotton": 82, "linen": 18}, "gsm": 220, "length_cm": 75, "width_cm": 130, "texture": "twill"},
    {"id": "FS-17", "roll": "ROLL-B", "title": "藏青补片样一", "lab": [29.5, 2.5, -19.0],
     "fiber": {"cotton": 80, "linen": 20}, "gsm": 223, "length_cm": 175, "width_cm": 135, "texture": "twill"},
    {"id": "FS-18", "roll": "ROLL-B", "title": "藏青补片样二", "lab": [29.8, 2.7, -19.1],
     "fiber": {"cotton": 81, "linen": 19}, "gsm": 230, "length_cm": 175, "width_cm": 135, "texture": "twill"},
    {"id": "FS-21", "roll": "ROLL-C", "title": "黛青混棉补片", "lab": [30.2, 3.1, -19.9],
     "fiber": {"cotton": 74, "linen": 26}, "gsm": 234, "length_cm": 230, "width_cm": 125, "texture": "twill"},
    {"id": "FS-26", "roll": "ROLL-D", "title": "海蓝涤纶光面样", "lab": [29.01, 2.02, -19.01],
     "fiber": {"polyester": 100}, "gsm": 170, "length_cm": 190, "width_cm": 140, "texture": "plain"},
    {"id": "FS-29", "roll": "ROLL-E", "title": "藏蓝拼条短卷", "lab": [29.1, 2.1, -19.1],
     "fiber": {"cotton": 82, "linen": 18}, "gsm": 222, "length_cm": 45, "width_cm": 130, "texture": "twill"},
]
POLICY = {"weights": {"color": 4, "fiber": 3, "gsm": 1, "texture": 1},
          "max_color_delta": 10, "max_fiber_gap": .38, "per_roll": 1}
OTHER_POLICY = {**POLICY, "max_color_delta": 1.0}
DEMOS = [
    ({"source_id": "FS-11", "length_cm": 90, "width_cm": 120}, "FS-17"),
    ({"source_id": "FS-11", "length_cm": 200, "width_cm": 120}, "FS-21"),
    ({"source_id": "FS-11", "length_cm": 250, "width_cm": 120}, None),
    ({"lab": [29, 2, -19], "fiber": {"polyester": 100}, "gsm": 170,
      "texture": "plain", "length_cm": 75, "width_cm": 120}, "FS-26"),
]
ORDER = {"pieces": [
    {"piece_id": "sleeve", "source_id": "FS-11", "length_cm": 40, "width_cm": 40},
    {"piece_id": "front", "source_id": "FS-11", "length_cm": 70, "width_cm": 40},
    {"piece_id": "cuff", "source_id": "FS-11", "length_cm": 30, "width_cm": 30},
]}
ORDER_ASSIGNMENTS = {"sleeve": "FS-17", "front": "FS-17", "cuff": "FS-29"}
WHOLE = {"pieces": [{"piece_id": "whole", "source_id": "FS-11", "length_cm": 390,
                     "width_cm": 120}]}
ORDER_DEMOS = [({"pieces": ORDER["pieces"]}, "FS-29"), (WHOLE, None)]
DEMOS = DEMOS + ORDER_DEMOS
COMMANDS = {
    "set-roll-length": "同步检查后的整卷可用长度至各样卡",
    "claim-cut": "凭样卡领取裁片所需长度，原子扣减整卷可用量",
    "confirm-order": "整套补片复核：按原配样优先重排并整单扣减",
}
